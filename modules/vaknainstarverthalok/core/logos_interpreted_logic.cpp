#include <iostream>
#include <string>
#include <vector>
#include <unordered_map>
#include <unordered_set>
#include <memory>
#include <algorithm>

struct Userset {
    std::string namespace_id;
    std::string object_id;
    std::string relation;

    bool operator==(const Userset& other) const {
        return namespace_id == other.namespace_id &&
               object_id == other.object_id &&
               relation == other.relation;
    }
};

struct User {
    bool is_userset;
    std::string user_id; 
    Userset userset;     
};

struct Tuple {
    std::string namespace_id;
    std::string object_id;
    std::string relation;
    User user;
    uint64_t timestamp;
};

enum class ChildRuleType {
    THIS,               
    COMPUTED_USERSET,   
    TUPLE_TO_USERSET    
};

struct ChildRule {
    ChildRuleType type;
    std::string computed_relation; 
    std::string tuple_relation;    
};

enum class OperatorType {
    UNION,
    INTERSECTION
};

struct RelationConfig {
    OperatorType op;
    std::vector<ChildRule> child_rules;
};

struct NamespaceConfig {
    std::string name;
    std::unordered_map<std::string, RelationConfig> relations;
};

class ZanzibarEngine {
private:
    std::vector<Tuple> tuple_store;
    std::unordered_map<std::string, NamespaceConfig> namespaces;

    std::string make_state_key(const std::string& user_id, const std::string& relation, const std::string& ns, const std::string& obj) const {
        return user_id + "||" + relation + "||" + ns + "||" + obj;
    }

    bool check_internal(const std::string& user_id, 
                        const std::string& relation, 
                        const std::string& ns, 
                        const std::string& obj, 
                        uint64_t snap_time, 
                        std::unordered_set<std::string>& visited) {
        
        std::string state_key = make_state_key(user_id, relation, ns, obj);
        if (visited.count(state_key)) {
            return false; 
        }
        visited.insert(state_key);

        auto ns_it = namespaces.find(ns);
        if (ns_it == namespaces.end()) {
            visited.erase(state_key);
            return false;
        }

        const auto& ns_config = ns_it->second;
        auto rel_it = ns_config.relations.find(relation);
        if (rel_it == ns_config.relations.end()) {
            visited.erase(state_key);
            return false;
        }

        const auto& rel_config = rel_it->second;
        bool final_result = (rel_config.op == OperatorType::INTERSECTION);

        for (const auto& rule : rel_config.child_rules) {
            bool rule_result = false;

            if (rule.type == ChildRuleType::THIS) {
                for (const auto& t : tuple_store) {
                    if (t.timestamp > snap_time) continue; 

                    if (t.namespace_id == ns && t.object_id == obj && t.relation == relation) {
                        if (!t.user.is_userset) {
                            if (t.user.user_id == user_id) {
                                rule_result = true;
                                break;
                            }
                        } else {
                            if (check_internal(user_id, t.user.userset.relation, t.user.userset.namespace_id, t.user.userset.object_id, snap_time, visited)) {
                                rule_result = true;
                                break;
                            }
                        }
                    }
                }
            } 
            else if (rule.type == ChildRuleType::COMPUTED_USERSET) {
                rule_result = check_internal(user_id, rule.computed_relation, ns, obj, snap_time, visited);
            } 
            else if (rule.type == ChildRuleType::TUPLE_TO_USERSET) {
                for (const auto& t : tuple_store) {
                    if (t.timestamp > snap_time) continue;

                    if (t.namespace_id == ns && t.object_id == obj && t.relation == rule.tuple_relation) {
                        if (t.user.is_userset) {
                            if (check_internal(user_id, rule.computed_relation, t.user.userset.namespace_id, t.user.userset.object_id, snap_time, visited)) {
                                rule_result = true;
                                break;
                            }
                        }
                    }
                }
            }

            if (rel_config.op == OperatorType::UNION) {
                if (rule_result) {
                    final_result = true;
                    break; 
                }
            } else { 
                final_result = final_result && rule_result;
                if (!final_result) {
                    break; 
                }
            }
        }

        visited.erase(state_key);
        return final_result;
    }

public:
    void add_namespace(const NamespaceConfig& config) {
        namespaces[config.name] = config;
    }

    void add_tuple(const std::string& ns, const std::string& obj, const std::string& rel, const User& usr, uint64_t ts) {
        tuple_store.push_back({ns, obj, rel, usr, ts});
    }

    bool check(const std::string& user_id, const std::string& relation, const std::string& ns, const std::string& obj, uint64_t snap_time) {
        std::unordered_set<std::string> visited;
        return check_internal(user_id, relation, ns, obj, snap_time, visited);
    }
};

int main() {
    ZanzibarEngine engine;

    NamespaceConfig folder_config;
    folder_config.name = "folder";
    RelationConfig folder_viewer;
    folder_viewer.op = OperatorType::UNION;
    folder_viewer.child_rules.push_back({ChildRuleType::THIS, "", ""});
    folder_config.relations["viewer"] = folder_viewer;
    engine.add_namespace(folder_config);

    NamespaceConfig doc_config;
    doc_config.name = "document";

    RelationConfig doc_viewer;
    doc_viewer.op = OperatorType::UNION;
    doc_viewer.child_rules.push_back({ChildRuleType::THIS, "", ""});
    doc_viewer.child_rules.push_back({ChildRuleType::COMPUTED_USERSET, "editor", ""});
    doc_viewer.child_rules.push_back({ChildRuleType::TUPLE_TO_USERSET, "viewer", "parent"});
    doc_config.relations["viewer"] = doc_viewer;

    RelationConfig doc_editor;
    doc_editor.op = OperatorType::UNION;
    doc_editor.child_rules.push_back({ChildRuleType::THIS, "", ""});
    doc_config.relations["editor"] = doc_editor;

    engine.add_namespace(doc_config);

    User parent_relation;
    parent_relation.is_userset = true;
    parent_relation.userset = {"folder", "folder_A", "member"};
    engine.add_tuple("document", "doc_1", "parent", parent_relation, 10);

    User alice_user;
    alice_user.is_userset = false;
    alice_user.user_id = "user:alice";
    engine.add_tuple("folder", "folder_A", "viewer", alice_user, 20);

    User bob_user;
    bob_user.is_userset = false;
    bob_user.user_id = "user:bob";
    engine.add_tuple("document", "doc_1", "editor", bob_user, 30);

    std::cout << std::boolalpha;
    std::cout << "=== Zanzibar Simulation Output ===" << std::endl;
    std::cout << "Alice is viewer of doc_1 (Inherited from folder): " 
              << engine.check("user:alice", "viewer", "document", "doc_1", 100) << std::endl;
    std::cout << "Bob is viewer of doc_1 (Inherited from editor): " 
              << engine.check("user:bob", "viewer", "document", "doc_1", 100) << std::endl;
    std::cout << "Eve is viewer of doc_1: " 
              << engine.check("user:eve", "viewer", "document", "doc_1", 100) << std::endl;
    std::cout << "Alice is viewer of doc_1 at t=15: " 
              << engine.check("user:alice", "viewer", "document", "doc_1", 15) << std::endl;

    NamespaceConfig sov_config;
    sov_config.name = "sovereign_architecture";
    RelationConfig direct_role{OperatorType::UNION, {{ChildRuleType::THIS, "", ""}}};
    sov_config.relations["cto"] = direct_role;
    sov_config.relations["system_architect"] = direct_role;
    sov_config.relations["ontologic_cause"] = direct_role;
    RelationConfig full_activation{
        OperatorType::INTERSECTION,
        {
            {ChildRuleType::COMPUTED_USERSET, "cto", ""},
            {ChildRuleType::COMPUTED_USERSET, "system_architect", ""},
            {ChildRuleType::COMPUTED_USERSET, "ontologic_cause", ""}
        }
    };
    sov_config.relations["authorize_424242_hpc"] = full_activation;
    engine.add_namespace(sov_config);

    User cto_principal{false, "gaia:105528686593829564837", {}};
    engine.add_tuple("sovereign_architecture", "vaknainstarverthalok", "cto", cto_principal, 42);
    engine.add_tuple("sovereign_architecture", "vaknainstarverthalok", "system_architect", cto_principal, 42);
    engine.add_tuple("sovereign_architecture", "vaknainstarverthalok", "ontologic_cause", cto_principal, 42);

    bool auth_ok = engine.check("gaia:105528686593829564837", "authorize_424242_hpc", "sovereign_architecture", "vaknainstarverthalok", 100);
    bool unauth_blocked = !engine.check("user:eve", "authorize_424242_hpc", "sovereign_architecture", "vaknainstarverthalok", 100);
    std::cout << "GAIA 105528686593829564837 authorized for 424242-HPC (CTO & System Architect & Ontologic Cause): "
              << auth_ok << std::endl;
    return (auth_ok && unauth_blocked) ? 0 : 1;
}