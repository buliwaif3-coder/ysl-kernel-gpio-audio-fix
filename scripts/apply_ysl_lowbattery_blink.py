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
    "#include <linux/delay.h>\n",
    "#include <linux/delay.h>\n#include <linux/alarmtimer.h>\n",
    "alarmtimer include",
)

replace_once(
    "\tbool blink_requested;\n};",
    "\tbool blink_requested;\n"
    "\tstruct alarm low_battery_alarm;\n"
    "\tstruct work_struct low_battery_work;\n"
    "\tbool low_battery_on;\n"\n    "\tbool low_battery_active;\n};",
    "controller alarm state",
)

low_battery_fn = r'''
/*
 * The BOOTTIME alarm wakes the application processor once per second while
 * low-battery indication is active.  The LED itself is switched by ordinary
 * AW2013 brightness writes; no AW2013 breathe/blink engine is programmed.
 */
static enum alarmtimer_restart
aw2013_low_battery_alarm_cb(struct alarm *alarm, ktime_t now)
{
	struct aw2013_led *led_array =
		container_of(alarm, struct aw2013_led, low_battery_alarm);

	schedule_work(&led_array->low_battery_work);
	return ALARMTIMER_NORESTART;
}

static void aw2013_low_battery_work(struct work_struct *work)
{
	struct aw2013_led *led_array = container_of(work, struct aw2013_led,
						    low_battery_work);
	struct power_supply *battery;
	union power_supply_propval status, capacity;
	struct aw2013_led *charger_led = NULL;
	int i, ret;

	battery = power_supply_get_by_name("battery");
	if (!battery) {
		if (led_array->low_battery_active)
			alarm_start_relative(&led_array->low_battery_alarm,
					     ktime_set(1, 0));
		return;
	}

	ret = power_supply_get_property(battery, POWER_SUPPLY_PROP_STATUS,
					&status);
	if (!ret)
		ret = power_supply_get_property(battery, POWER_SUPPLY_PROP_CAPACITY,
						&capacity);
	power_supply_put(battery);
	if (ret || capacity.intval < 0 || capacity.intval > 100) {
		/* A transient battery read must not silently stop low-battery blink. */
		if (led_array->low_battery_active)
			alarm_start_relative(&led_array->low_battery_alarm,
					     ktime_set(1, 0));
		return;
	}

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
		alarm_cancel(&led_array->low_battery_alarm);
		led_array->low_battery_active = false;
		led_array->low_battery_on = false;
		charger_led->blink_requested = false;
		charger_led->cdev.brightness = charger_led->cdev.max_brightness;
		aw2013_apply_brightness_locked(charger_led,
					       charger_led->cdev.max_brightness);
	} else if (!led_array->charger_connected &&
		   status.intval != POWER_SUPPLY_STATUS_CHARGING &&
		   capacity.intval <= 20) {
		led_array->low_battery_active = true;
		led_array->low_battery_on = !led_array->low_battery_on;
		charger_led->blink_requested = false;
		charger_led->cdev.brightness = led_array->low_battery_on ?
			charger_led->cdev.max_brightness : LED_OFF;
		aw2013_apply_brightness_locked(charger_led,
					       charger_led->cdev.brightness);
		alarm_start_relative(&led_array->low_battery_alarm,
				     ktime_set(1, 0));
	} else {
		alarm_cancel(&led_array->low_battery_alarm);
		led_array->low_battery_active = false;
		led_array->low_battery_on = false;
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
    "software low-battery alarm and worker",
)

replace_once(
    "\tif (event == PSY_EVENT_PROP_CHANGED)\n"
    "\t\tschedule_work(&led_array->charger_work);",
    "\tif (event == PSY_EVENT_PROP_CHANGED) {\n"
    "\t\tschedule_work(&led_array->charger_work);\n"
    "\t\tschedule_work(&led_array->low_battery_work);\n"
    "\t}",
    "refresh LED state on battery notifications",
)

replace_once(
    "\tINIT_WORK(&led_array->charger_work, aw2013_charger_work);",
    "\tINIT_WORK(&led_array->charger_work, aw2013_charger_work);\n"
    "\tINIT_WORK(&led_array->low_battery_work, aw2013_low_battery_work);\n"
    "\talarm_init(&led_array->low_battery_alarm, ALARM_BOOTTIME,\n"
    "\t\t    aw2013_low_battery_alarm_cb);",
    "initialize low-battery alarm",
)

replace_once(
    "\tschedule_work(&led_array->charger_work);\n\n\treturn 0;",
    "\tschedule_work(&led_array->charger_work);\n"
    "\tschedule_work(&led_array->low_battery_work);\n\n\treturn 0;",
    "initial low-battery state evaluation",
)

replace_once(
    "\tpower_supply_unreg_notifier(&led_array->psy_nb);\n"
    "\tcancel_work_sync(&led_array->charger_work);",
    "\tpower_supply_unreg_notifier(&led_array->psy_nb);\n"
    "\talarm_cancel(&led_array->low_battery_alarm);\n"
    "\tcancel_work_sync(&led_array->low_battery_work);\n"
    "\tcancel_work_sync(&led_array->charger_work);",
    "cancel alarm and work during remove",
)

path.write_text(source)
print("Applied software-only AW2013 brightness blinking with a BOOTTIME wake alarm.")
