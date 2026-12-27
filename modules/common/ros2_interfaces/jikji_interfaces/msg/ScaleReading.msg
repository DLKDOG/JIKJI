# Task 3-C Zone_L Digital Scale Voting Result (`/perception/scale_reading`)
builtin_interfaces/Time stamp
string dispatch_id
string printer_type             # "color_laser_mfp"
string workcell_zone            # "Zone_L"
string toner_slot               # "K" | "C" | "M" | "Y"
bool single_arm_level_ok
float64[5] raw_frame_readings_g
float64 vision_ocr_weight_g
float64 estimated_remaining_pct
string decision                 # "REINSERT_OK" | "LOW_TONER_ALERT" | "REPLACE_RECOMMENDED"
