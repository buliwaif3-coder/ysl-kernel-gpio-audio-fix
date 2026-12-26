#!/usr/bin/env python3
from pathlib import Path

root = Path("external-lk2nd")
rules_path = root / "lk2nd/device/dts/msm8953/rules.mk"
dts_path = root / "lk2nd/device/dts/msm8953/msm8953-xiaomi-ysl.dts"

rules = rules_path.read_text()
if "msm8953-xiaomi-ysl.dtb" in rules:
    raise SystemExit("YSL DTB is already listed in rules.mk; refusing duplicate insertion")

adtbs_marker = "\t$(LOCAL_DIR)/msm8953-xiaomi-vince.dtb \\\n"
adtbs_end_marker = "\t$(LOCAL_DIR)/sdm632-qrd-sku4.dtb \\\n"
qcdtbs_marker = "\t$(LOCAL_DIR)/sdm450-samsung-r04.dtb \\"
if rules.count(adtbs_marker) != 1:
    raise SystemExit("Could not uniquely locate ADTBS insertion point")
if rules.count(adtbs_end_marker) != 1:
    raise SystemExit("Could not uniquely locate ADTBS list terminator")
qcdtbs_index = rules.find("QCDTBS +=")
if qcdtbs_index < 0:
    raise SystemExit("Could not find QCDTBS assignment")
qcdtbs_rules = rules[qcdtbs_index:]
if qcdtbs_rules.count(qcdtbs_marker) != 1:
    raise SystemExit("Could not uniquely locate QCDTBS insertion point")

rules = rules.replace(
    adtbs_marker,
    adtbs_marker + "\t$(LOCAL_DIR)/msm8953-xiaomi-ysl.dtb \\\n",
    1,
)
qcdtbs_rules = qcdtbs_rules.replace(
    qcdtbs_marker,
    qcdtbs_marker + "\n\t$(LOCAL_DIR)/msm8953-xiaomi-ysl.dtb\n",
    1,
)
rules = rules[:qcdtbs_index] + qcdtbs_rules

dts = '''// SPDX-License-Identifier: GPL-2.0-only

/dts-v1/;

#include <skeleton64.dtsi>
#include <lk2nd.dtsi>

/ {
	qcom,msm-id = <QCOM_ID_MSM8953 0>;
	qcom,board-id = <8 0>;
};

&lk2nd {
	model = "Xiaomi Redmi S2/Y2 (ysl)";
	compatible = "xiaomi,ysl";
	lk2nd,match-panel;

	panel {
		compatible = "xiaomi,ysl-panel", "lk2nd,panel";

		qcom,mdss_dsi_auo_hd720_video {
			compatible = "xiaomi,ysl-ili7807d";
		};
		qcom,mdss_dsi_sc_ili9881c_hd720_video {
			compatible = "xiaomi,ysl-ili9881c";
		};
		qcom,mdss_dsi_truly_hd720_video {
			compatible = "xiaomi,ysl-hx8394f";
		};
	};
};
'''
if dts_path.exists():
    raise SystemExit("YSL DTS already exists; refusing to overwrite")
rules_path.write_text(rules)
dts_path.write_text(dts)
print(f"Patched {rules_path}")
print(f"Created {dts_path}")
print("YSL DTB is included in both ADTBS and QCDTBS")
