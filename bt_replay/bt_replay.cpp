// bt_replay: load a behavior tree in BehaviorTree.CPP 4 and tick it once per case (report §7.3, §7.5).
//
// The VisualCheck answers are NOT computed here. They come from the visual checker cache
// (scripts/visual_check.py), so every decision is made by the real BT engine while each
// (condition, image) pair is judged by Qwen only once.
//
// Usage:
//   bt_replay --check TREE.xml            -> prints "OK", or "INVALID<TAB>message" and exits 2
//   bt_replay TREE.xml CASES.tsv          -> one output line per case
//
// CASES.tsv, one line per (case, condition):    case_id <TAB> condition <TAB> yes|no|unclear
// Output, one line per case, in input order:     case_id <TAB> ContinueTask|RequestRecovery|NONE <TAB> abstain(0/1)
//
// Node semantics (the 6 allowed nodes):
//   VisualCheck(condition)  yes -> SUCCESS, no -> FAILURE, unclear -> FAILURE + abstain flag
//   ContinueTask / RequestRecovery  record the decision (first one reached) and return SUCCESS
//   Sequence, Fallback, Inverter    built-in BT.CPP nodes
// A case where the tree asks for a condition that has no answer is an error (exit 3): the
// caller must provide an answer for every condition in the tree.

#include <behaviortree_cpp/bt_factory.h>

#include <fstream>
#include <iostream>
#include <map>
#include <sstream>
#include <string>
#include <vector>

struct ReplayState {
  std::map<std::string, std::string> answers;  // condition -> yes/no/unclear for the current case
  std::string decision;                         // first decision node reached
  bool abstain = false;
};

static std::string trim(const std::string& s) {
  const auto b = s.find_first_not_of(" \t\r\n");
  if (b == std::string::npos) return "";
  const auto e = s.find_last_not_of(" \t\r\n");
  return s.substr(b, e - b + 1);
}

class VisualCheck : public BT::ConditionNode {
 public:
  VisualCheck(const std::string& name, const BT::NodeConfig& config, ReplayState* state)
      : BT::ConditionNode(name, config), state_(state) {}

  static BT::PortsList providedPorts() {
    return {BT::InputPort<std::string>("condition", "visual condition in plain English")};
  }

  BT::NodeStatus tick() override {
    auto cond = getInput<std::string>("condition");
    if (!cond) throw BT::RuntimeError("VisualCheck: missing port 'condition'");
    const auto it = state_->answers.find(trim(cond.value()));
    if (it == state_->answers.end())
      throw BT::RuntimeError("no answer for condition: " + trim(cond.value()));
    if (it->second == "yes") return BT::NodeStatus::SUCCESS;
    if (it->second == "unclear") state_->abstain = true;
    return BT::NodeStatus::FAILURE;
  }

 private:
  ReplayState* state_;
};

class Decision : public BT::SyncActionNode {
 public:
  Decision(const std::string& name, const BT::NodeConfig& config, ReplayState* state, std::string label)
      : BT::SyncActionNode(name, config), state_(state), label_(std::move(label)) {}
  static BT::PortsList providedPorts() { return {}; }
  BT::NodeStatus tick() override {
    if (state_->decision.empty()) state_->decision = label_;
    return BT::NodeStatus::SUCCESS;
  }

 private:
  ReplayState* state_;
  std::string label_;
};

static std::string read_file(const std::string& path) {
  std::ifstream in(path);
  if (!in) throw std::runtime_error("cannot open " + path);
  std::stringstream ss;
  ss << in.rdbuf();
  return ss.str();
}

static void register_nodes(BT::BehaviorTreeFactory& factory, ReplayState* state) {
  factory.registerNodeType<VisualCheck>("VisualCheck", state);
  factory.registerNodeType<Decision>("ContinueTask", state, std::string("ContinueTask"));
  factory.registerNodeType<Decision>("RequestRecovery", state, std::string("RequestRecovery"));
}

int main(int argc, char** argv) {
  std::vector<std::string> args(argv + 1, argv + argc);
  ReplayState state;
  BT::BehaviorTreeFactory factory;
  register_nodes(factory, &state);

  if (args.size() == 2 && args[0] == "--check") {
    try {
      auto checked = factory.createTreeFromText(read_file(args[1]));
      (void)checked;
      std::cout << "OK\n";
      return 0;
    } catch (const std::exception& e) {
      std::string msg = e.what();
      for (auto& c : msg) if (c == '\n' || c == '\t') c = ' ';
      std::cout << "INVALID\t" << msg << "\n";
      return 2;
    }
  }
  if (args.size() != 2) {
    std::cerr << "usage: bt_replay --check TREE.xml | bt_replay TREE.xml CASES.tsv\n";
    return 1;
  }

  BT::Tree tree;
  try {
    tree = factory.createTreeFromText(read_file(args[0]));
  } catch (const std::exception& e) {
    std::cerr << "INVALID tree: " << e.what() << "\n";
    return 2;
  }

  // Read cases, keeping the order in which case ids first appear.
  std::ifstream in(args[1]);
  if (!in) {
    std::cerr << "cannot open " << args[1] << "\n";
    return 1;
  }
  std::vector<std::string> order;
  std::map<std::string, std::map<std::string, std::string>> cases;
  std::string line;
  while (std::getline(in, line)) {
    if (trim(line).empty()) continue;
    std::stringstream ss(line);
    std::string id, cond, ans;
    if (!std::getline(ss, id, '\t') || !std::getline(ss, cond, '\t') || !std::getline(ss, ans)) {
      std::cerr << "bad line: " << line << "\n";
      return 1;
    }
    ans = trim(ans);
    if (ans != "yes" && ans != "no" && ans != "unclear") {
      std::cerr << "bad answer '" << ans << "' in line: " << line << "\n";
      return 1;
    }
    if (!cases.count(id)) order.push_back(id);
    cases[id][trim(cond)] = ans;
  }

  for (const auto& id : order) {
    state.answers = cases[id];
    state.decision.clear();
    state.abstain = false;
    try {
      tree.tickWhileRunning();
    } catch (const std::exception& e) {
      std::cerr << "case " << id << ": " << e.what() << "\n";
      return 3;
    }
    tree.haltTree();  // reset every node before the next case
    std::cout << id << "\t" << (state.decision.empty() ? "NONE" : state.decision) << "\t"
              << (state.abstain ? 1 : 0) << "\n";
  }
  return 0;
}
