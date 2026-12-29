// An offline MoveIt 2 planner. No trajectory action clients or hardware interfaces.
#include <moveit/planning_scene/planning_scene.hpp>
#include <moveit/robot_state/cartesian_interpolator.hpp>
#include <pluginlib/class_loader.hpp>
#include <rclcpp/rclcpp.hpp>
#include <srdfdom/model.h>
#include <urdf_parser/urdf_parser.h>

#include <algorithm>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <stdexcept>

namespace mc = moveit::core;
using State = mc::RobotState;
using Path = std::vector<mc::RobotStatePtr>;
using Pose = Eigen::Isometry3d;
using Vec = Eigen::Vector3d;

static void require(bool ok, const char* message) {
  if (!ok) throw std::runtime_error(message);
}

static Pose pose(double x, double y, double z, double tilt = 0) {
  Pose p = Pose::Identity();
  p.linear() = Eigen::AngleAxisd(tilt, Vec::UnitY()).toRotationMatrix();
  p.translation() = Vec(x, y, z);
  return p;
}

class Planner {
  pluginlib::ClassLoader<kinematics::KinematicsBase> loader_{"moveit_core", "kinematics::KinematicsBase"};
  rclcpp::Node::SharedPtr node_;
  mc::RobotModelPtr model_;
  const mc::JointModelGroup* group_;
  planning_scene::PlanningScenePtr scene_;
  const mc::LinkModel* tip_;
  static constexpr double panel = 0.530;
  const std::vector<double> parked_{0, -1.95, 2.45, 0.75, 0, 0};

  void check(State& s) const {
    s.update();
    require(s.satisfiesBounds(group_), "joint limit");
    require(!scene_->isStateColliding(s, "arm"), "self or body collision");
    // Half-space approximation. Only the narrow probe may enter the button recess.
    for (const auto* name : {"fore", "wrist", "probe"})
      require(s.getGlobalLinkTransform(name).translation().x() < panel - 0.030, "panel collision");
    require(s.getGlobalLinkTransform(tip_).translation().x() <= panel + 0.009, "stroke limit");
  }

  State solve(const State& seed, const Pose& target) const {
    State s(seed);
    require(s.setFromIK(group_, target, "tip", 0.035), "KDL IK failed");
    check(s);
    const auto& actual = s.getGlobalLinkTransform(tip_);
    require((actual.translation() - target.translation()).norm() < 0.0001, "IK residual");
    require((actual.linear().col(0) - target.linear().col(0)).norm() < .001, "axis residual");
    return s;
  }

  Path freePath(const State& a, const State& b) const {
    // Quintic progress gives zero velocity and acceleration at each stop.
    Path path;
    const int count = std::max(36, int(std::ceil(a.distance(b, group_) * 28)));
    for (int i = 0; i <= count; ++i) {
      double u = double(i) / count;
      auto p = std::make_shared<State>(a);
      a.interpolate(b, u*u*u*(10 + u*(-15 + 6*u)), *p, group_);
      check(*p);
      require(p->getGlobalLinkTransform(tip_).translation().x() < panel - .015, "unsafe free path");
      path.push_back(p);
    }
    return path;
  }

  Path line(const State& a, const Pose& end) const {
    Path path;
    double fraction = mc::CartesianInterpolator::computeCartesianPath(
        &a, group_, path, tip_, end, true, mc::MaxEEFStep(0.0015),
        mc::CartesianPrecision{}, {}, kinematics::KinematicsQueryOptions{});
    require(fraction > .999999 && path.size() >= 2, "incomplete Cartesian stroke");
    Vec start = a.getGlobalLinkTransform(tip_).translation();
    Vec axis = (end.translation() - start).normalized();
    for (size_t i = 0; i < path.size(); ++i) {
      check(*path[i]);
      const auto& tf = path[i]->getGlobalLinkTransform(tip_);
      require((tf.translation()-start).cross(axis).norm() < .00025, "line deviation");
      require((tf.linear().col(0)-end.linear().col(0)).norm() < .001, "tool axis changed");
      if (i) require(path[i]->distance(*path[i-1], group_) < .15, "IK branch jump");
    }
    require((path.back()->getGlobalLinkTransform(tip_).translation()-end.translation()).norm()<.00015,
            "incomplete endpoint");
    return path;
  }

  void emit(std::ostream& out, const char* stage, const Path& path, double min_duration) const {
    double dt = min_duration / (path.size()-1);
    for (size_t i = 1; i < path.size(); ++i) {
      const auto* a = path[i-1]->getVariablePositions();
      const auto* b = path[i]->getVariablePositions();
      for (size_t j = 0; j < model_->getVariableCount(); ++j)
        dt = std::max(dt, std::abs(b[j]-a[j]) / 1.2);
    }
    for (size_t i = 1; i < path.size(); ++i) {
      const State& s = *path[i];
      out << stage << ',' << dt;
      for (size_t j = 0; j < model_->getVariableCount(); ++j) out << ',' << s.getVariablePositions()[j];
      for (const auto* link : {"shoulder", "fore", "wrist", "probe", "tip", "optical"}) {
        const auto& t = s.getGlobalLinkTransform(link);
        for (int k=0; k<3; ++k) out << ',' << t.translation()[k];
      }
      const auto& camera = s.getGlobalLinkTransform("optical");
      for (int r=0; r<3; ++r) for (int c=0; c<3; ++c) out << ',' << camera.linear()(r,c);
      out << '\n';
    }
  }

public:
  Planner(const std::string& dir) {
    node_ = std::make_shared<rclcpp::Node>("lift_ik", rclcpp::NodeOptions().start_parameter_services(false));
    auto urdf = urdf::parseURDFFile(dir + "/lift.urdf");
    auto srdf = std::make_shared<srdf::Model>();
    require(urdf && srdf->initFile(*urdf, dir + "/lift.srdf"), "invalid robot model");
    model_ = std::make_shared<mc::RobotModel>(urdf, srdf);
    group_ = model_->getJointModelGroup("arm");
    tip_ = model_->getLinkModel("tip");
    require(group_ && tip_ && group_->getVariableCount()==6, "missing chain");
    auto solver = loader_.createSharedInstance("kdl_kinematics_plugin/KDLKinematicsPlugin");
    require(solver->initialize(node_, *model_, "arm", "base", {"tip"}, .005), "KDL init failed");
    model_->setKinematicsAllocators({{"arm", [solver](auto*) { return solver; }}});
    scene_ = std::make_shared<planning_scene::PlanningScene>(model_);
  }

  void run(double camera_y, double camera_z, const Vec* button) {
    State park(model_);
    park.setToDefaultValues();
    park.setJointGroupPositions(group_, parked_);
    check(park);
    auto observe = solve(park, pose(.380, camera_y, camera_z - .050));
    auto look = freePath(park, observe);
    std::ostringstream output;
    output << std::setprecision(12) << "stage,dt,q0,q1,q2,q3,q4,q5";
    for (auto name : {"shoulder","elbow","wrist","rod","tip","camera"})
      for (auto axis : {"x","y","z"}) output << ',' << name << '_' << axis;
    for (int k=0;k<9;++k) output << ",r" << k;
    output << '\n';
    emit(output, "OBSERVE", look, 1.65);
    if (!button) { std::cout << output.str(); return; }
    require(button->allFinite() && std::abs(button->x()-panel) < .030, "bad depth");
    std::string why;
    for (double degrees : {0., 5., -5., 10., -10.}) {
      try {
        Pose center = pose(button->x(), button->y(), button->z(), degrees * M_PI / 180.);
        auto at = [&](double d) {
          Pose p = center;
          p.translation() += d * p.linear().col(0);
          return p;
        };
        auto pre = solve(observe, at(-.090));
        auto free = freePath(observe, pre);
        auto approach = line(pre, at(-.010));
        auto press = line(*approach.back(), at(.006));
        auto retreat = line(*press.back(), at(-.090));
        auto stow = freePath(*retreat.back(), park);
        emit(output, "FREE", free, .85);
        emit(output, "APPROACH", approach, 1.10);
        emit(output, "PRESS", press, .80);
        emit(output, "RETREAT", retreat, 1.20);
        emit(output, "STOW", stow, 1.95);
        std::cout << output.str();
        return;
      } catch (const std::runtime_error& e) { why = e.what(); }
    }
    throw std::runtime_error("no feasible stroke: " + why);
  }
};

int main(int argc, char** argv) {
  if (argc != 4 && argc != 7) {
    std::cerr << "usage: lift_plan MODEL_DIR camera_y camera_z [x y z]\n";
    return 2;
  }
  try {
    rclcpp::init(0, nullptr);
    Planner planner(argv[1]);
    Vec p = Vec::Zero();
    if (argc == 7) p = Vec(std::stod(argv[4]), std::stod(argv[5]), std::stod(argv[6]));
    const double y = std::stod(argv[2]), h = std::stod(argv[3]);
    require(std::isfinite(y) && std::abs(y) < .15, "bad camera offset");
    require(std::isfinite(h) && h > .80 && h < 1.3, "bad observation height");
    planner.run(y, h, argc == 7 ? &p : nullptr);
    rclcpp::shutdown();
    return 0;
  } catch (const std::exception& e) {
    std::cerr << "Planning rejected: " << e.what() << '\n';
    return 1;
  }
}
