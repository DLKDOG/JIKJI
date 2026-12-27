# 10Hz + Event-driven Scene Safety & Interlock Judgment (`/perception/scene_judgment`)
builtin_interfaces/Time stamp
string zone_id
string scene_status             # CLEAR | HUMAN_PRESENT | SCENE_BLOCKED | UNKNOWN_OBJECT_PRESENT
float64 clear_hold_duration_s   # >= 2.0s required for Task 4 Dual Confirmation Gate
bool refill_interlock_ready
string advisory_decision        # PROCEED | WAIT | STOP
float64 ttl_s
