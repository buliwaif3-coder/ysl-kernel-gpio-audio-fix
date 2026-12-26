#!/usr/bin/env python3
from pathlib import Path

root = Path("external-lk2nd")
rules_path = root / "lk2nd/device/dts/msm8953/rules.mk"
dts_path = root / "lk2nd/device/dts/msm8953/msm8953-xiaomi-ysl.dts"

rules = rules_path.read_text()
if "msm8953-xiaomi-ysl.dtb" in rules or dts_path.exists():
    raise SystemExit("YSL DTB already exists; refusing duplicate insertion")

adtbs_marker = "\t$(LOCAL_DIR)/msm8953-xiaomi-vince.dtb \\\n"
adtbs_end_marker = "\t$(LOCAL_DIR)/sdm632-qrd-sku4.dtb \\\n"
qcdtbs_marker = "\t$(LOCAL_DIR)/sdm450-samsung-r04.dtb \\"

if rules.count(adtbs_marker) != 1:
    raise SystemExit("Could not uniquely locate ADTBS insertion point")
if rules.count(adtbs_end_marker) != 1:
    raise SystemExit("Could not uniquely locate ADTBS list terminator")

# Add YSL to the list of appended DTBs.
rules = rules.replace(
    adtbs_marker,
    adtbs_marker + "\t$(LOCAL_DIR)/msm8953-xiaomi-ysl.dtb \\\n",
    1,
)

# Fix the existing dangling continuation at the end of ADTBS. Without this,
# make treats the following QCDTBS assignment as an ADTBS file dependency.
rules = rules.replace(
    adtbs_end_marker,
    "\t$(LOCAL_DIR)/sdm632-qrd-sku4.dtb\n",
    1,
)

# Recalculate the offset after changing the ADTBS section.
qcdtbs_index = rules.find("QCDTBS +=")
if qcdtbs_index < 0:
    raise SystemExit("Could not find QCDTBS assignment")
qcdtbs_rules = rules[qcdtbs_index:]
if qcdtbs_rules.count(qcdtbs_marker) != 1:
    raise SystemExit("Could not uniquely locate QCDTBS insertion point")

qcdtbs_rules = qcdtbs_rules.replace(
    qcdtbs_marker,
    qcdtbs_marker + "\n\t$(LOCAL_DIR)/msm8953-xiaomi-ysl.dtb\n",
    1,
)
rules = rules[:qcdtbs_index] + qcdtbs_rules

adtbs_section = rules.split("QCDTBS +=", 1)[0]
qcdtbs_section = rules.split("QCDTBS +=", 1)[1]
if adtbs_section.rstrip().endswith("\\"):
    raise SystemExit("ADTBS still has a dangling continuation")
if not qcdtbs_section.rstrip().endswith("msm8953-xiaomi-ysl.dtb"):
    raise SystemExit("QCDTBS does not terminate with the YSL DTB")
if rules.count("msm8953-xiaomi-ysl.dtb") != 2:
    raise SystemExit("Expected exactly two YSL DTB entries (ADTBS and QCDTBS)")

dts = '''// SPDX-License-Identifier: GPL-2.0-only

/dts-v1/;

#include <skeleton64.dtsi>
#include <lk2nd.dtsi>

/ {
\tqcom,msm-id = <QCOM_ID_MSM8953 0>;
\tqcom,board-id = <8 0>;
};

&lk2nd {
\tmodel = "Xiaomi Redmi S2/Y2 (ysl)";
\tcompatible = "xiaomi,ysl";
\tlk2nd,match-panel;

\tpanel {
\t\tcompatible = "xiaomi,ysl-panel", "lk2nd,panel";

\t\tqcom,mdss_dsi_auo_hd720_video {
\t\t\tcompatible = "xiaomi,ysl-ili7807d";
\t\t};
\t\tqcom,mdss_dsi_sc_ili9881c_hd720_video {
\t\t\tcompatible = "xiaomi,ysl-ili9881c";
\t\t};
\t\tqcom,mdss_dsi_truly_hd720_video {
\t\t\tcompatible = "xiaomi,ysl-hx8394f";
\t\t};
\t};
};
'''

rules_path.write_text(rules)
dts_path.write_text(dts)
print(f"Patched {rules_path}")
print(f"Created {dts_path}")
print("YSL DTB is included in both ADTBS and QCDTBS")
