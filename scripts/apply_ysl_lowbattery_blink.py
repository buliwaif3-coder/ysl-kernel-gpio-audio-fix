#!/usr/bin/env python3
from pathlib import Path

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
    "\tstruct delayed_work low_battery_work;\n};",
    "controller state",
)

replace_once(
    "\t\taw2013_apply_brightness_locked(charger_led, brightness);\n"
    "\t}\n\nunlock:\n"
    "\tmutex_unlock(&led_array->lock);",
    "\t\taw2013_apply_brightness_locked(charger_led, brightness);\n"
    "\t}\n\nunlock:\n"
    "\tschedule_delayed_work(&led_array->low_battery_work, 0);\n"
    "\tmutex_unlock(&led_array->lock);",
    "queue one-shot battery-state evaluation after every power-supply notification",
)

low_battery_fn = r'''
/*
 * AW2013 runs the low-battery blink autonomously.  Do not use a periodic
 * delayed-work timer here: it stops while the application CPU is suspended.
 */
static void aw2013_low_battery_work(struct work_struct *work)
{
	struct aw2013_led *led_array = container_of(to_delayed_work(work),
						    struct aw2013_led,
						    low_battery_work);
	struct power_supply *battery;
	union power_supply_propval status, capacity;
	struct aw2013_led *charger_led = NULL;
	int i, ret;

	battery = power_supply_get_by_name("battery");
	if (!battery)
		return;

	ret = power_supply_get_property(battery, POWER_SUPPLY_PROP_STATUS,
					&status);
	if (!ret)
		ret = power_supply_get_property(battery, POWER_SUPPLY_PROP_CAPACITY,
						&capacity);
	power_supply_put(battery);
	if (ret || capacity.intval < 0 || capacity.intval > 100)
		return;

	mutex_lock(&led_array->lock);
	for (i = 0; i < led_array->num_leds; i++) {
		if (led_array[i].id == AW2013_CHARGER_LED_ID) {
			charger_led = &led_array[i];
			break;
		}
	}

	if (!charger_led)
		goto unlock;

	if ((status.intval == POWER_SUPPLY_STATUS_CHARGING ||
	     led_array->charger_connected) && capacity.intval < 100) {
		/* Charging always wins: steady charge indication, never blink. */
		charger_led->blink_requested = false;
		aw2013_apply_brightness_locked(charger_led,
					       charger_led->cdev.max_brightness);
	} else if (!led_array->charger_connected &&
		   status.intval != POWER_SUPPLY_STATUS_CHARGING &&
		   capacity.intval <= 20) {
		/*
		 * AW2013 timing fields are hardware time codes, not milliseconds.
		 * 0.13s rise + 0.52s hold + 0.13s fall + 1.04s off
		 * gives an autonomous ~1.82s cycle without waking the CPU.
		 */
		charger_led->pdata->rise_time_ms = 0;
		charger_led->pdata->hold_time_ms = 2;
		charger_led->pdata->fall_time_ms = 0;
		charger_led->pdata->off_time_ms = 3;
		aw2013_led_blink_set(charger_led, 1);
	} else {
		charger_led->blink_requested = false;
		charger_led->cdev.brightness = LED_OFF;
		aw2013_apply_brightness_locked(charger_led, LED_OFF);
	}

unlock:
	mutex_unlock(&led_array->lock);
}
'''

replace_once(
    "static int aw2013_power_supply_changed(struct notifier_block *nb,",
    low_battery_fn + "\nstatic int aw2013_power_supply_changed(struct notifier_block *nb,",
    "autonomous hardware blink state handler",
)

replace_once(
    "\tINIT_WORK(&led_array->charger_work, aw2013_charger_work);",
    "\tINIT_WORK(&led_array->charger_work, aw2013_charger_work);\n"
    "\tINIT_DELAYED_WORK(&led_array->low_battery_work,\n"
    "\t\t\t   aw2013_low_battery_work);",
    "one-shot work initialization",
)

replace_once(
    "\tcancel_work_sync(&led_array->charger_work);",
    "\tcancel_work_sync(&led_array->charger_work);\n"
    "\tcancel_delayed_work_sync(&led_array->low_battery_work);",
    "one-shot work cleanup",
)

path.write_text(source)
print("Applied AW2013 autonomous low-battery blink; only leds-aw2013.c is modified.")
