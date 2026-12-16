#!/usr/bin/env python3
from pathlib import Path
import sys

path = Path("techpack/xiaomi-msm8953/leds/leds-aw2013.c")
source = path.read_text()

def replace_once(old, new, label):
    global source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"Refusing unsafe AW2013 edit ({label}): expected 1 match, found {count}")
    source = source.replace(old, new, 1)

replace_once(
    "#include <linux/power_supply.h>\n",
    "#include <linux/power_supply.h>\n#include <linux/workqueue.h>\n",
    "workqueue include",
)

replace_once(
    "\tbool blink_requested;\n};",
    "\tbool blink_requested;\n"
    "\tstruct delayed_work low_battery_work;\n"
    "\tbool low_battery_blink_on;\n};",
    "controller state",
)

replace_once(
    "\tif (led_array->charger_connected == !!supplied)\n"
    "\t\tgoto unlock;",
    "\tif (led_array->charger_connected == !!supplied) {\n"
    "\t\tschedule_delayed_work(&led_array->low_battery_work, 0);\n"
    "\t\tgoto unlock;\n"
    "\t}",
    "unchanged charger state notification",
)

replace_once(
    "\t\taw2013_apply_brightness_locked(charger_led, brightness);\n"
    "\t}\n\nunlock:\n"
    "\tmutex_unlock(&led_array->lock);",
    "\t\taw2013_apply_brightness_locked(charger_led, brightness);\n"
    "\t}\n"
    "\tschedule_delayed_work(&led_array->low_battery_work, 0);\n\n"
    "unlock:\n"
    "\tmutex_unlock(&led_array->lock);",
    "start low-battery monitor after charger state change",
)

low_battery_fn = r'''
static void aw2013_low_battery_work(struct work_struct *work)
{
	struct aw2013_led *led_array = container_of(to_delayed_work(work),
						    struct aw2013_led,
						    low_battery_work);
	struct power_supply *battery;
	union power_supply_propval status, capacity;
	struct aw2013_led *charger_led = NULL;
	enum led_brightness brightness;
	bool repeat = false;
	int i, ret;

	battery = power_supply_get_by_name("battery");
	if (!battery)
		goto retry;

	ret = power_supply_get_property(battery, POWER_SUPPLY_PROP_STATUS,
					&status);
	if (!ret)
		ret = power_supply_get_property(battery, POWER_SUPPLY_PROP_CAPACITY,
						&capacity);
	power_supply_put(battery);
	if (ret)
		goto retry;

	mutex_lock(&led_array->lock);
	for (i = 0; i < led_array->num_leds; i++) {
		if (led_array[i].id == AW2013_CHARGER_LED_ID) {
			charger_led = &led_array[i];
			break;
		}
	}

	if (charger_led) {
		if (status.intval == POWER_SUPPLY_STATUS_CHARGING &&
		    capacity.intval >= 0 && capacity.intval < 100) {
			led_array->low_battery_blink_on = false;
			brightness = charger_led->cdev.max_brightness;
		} else if (capacity.intval >= 0 && capacity.intval <= 20) {
			led_array->low_battery_blink_on =
				!led_array->low_battery_blink_on;
			brightness = led_array->low_battery_blink_on ?
				charger_led->cdev.max_brightness : LED_OFF;
			repeat = true;
		} else {
			led_array->low_battery_blink_on = false;
			brightness = LED_OFF;
		}

		aw2013_apply_brightness_locked(charger_led, brightness);
	}
	mutex_unlock(&led_array->lock);

	if (repeat)
		schedule_delayed_work(&led_array->low_battery_work,
				      msecs_to_jiffies(500));
	return;

retry:
	schedule_delayed_work(&led_array->low_battery_work,
			      msecs_to_jiffies(2000));
}
'''

replace_once(
    "static int aw2013_power_supply_changed(struct notifier_block *nb,",
    low_battery_fn + "\nstatic int aw2013_power_supply_changed(struct notifier_block *nb,",
    "low-battery delayed worker insertion",
)

replace_once(
    "\tINIT_WORK(&led_array->charger_work, aw2013_charger_work);",
    "\tINIT_WORK(&led_array->charger_work, aw2013_charger_work);\n"
    "\tINIT_DELAYED_WORK(&led_array->low_battery_work,\n"
    "\t\t\t   aw2013_low_battery_work);",
    "delayed work initialization",
)

replace_once(
    "\tcancel_work_sync(&led_array->charger_work);",
    "\tcancel_work_sync(&led_array->charger_work);\n"
    "\tcancel_delayed_work_sync(&led_array->low_battery_work);",
    "delayed work cleanup",
)

path.write_text(source)
print("Applied low-battery blink logic to AW2013 driver only.")
