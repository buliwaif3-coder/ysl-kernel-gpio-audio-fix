YSL 4.19 — збірка ядра Redmi S2 (ysl)

Репозиторій уже налаштований. НЕ потрібно повторно завантажувати архів,
перезаливати файли або створювати новий репозиторій.

Джерело ядра:
Mika-Room/mi8953-kernel
commit: 1d8096f7bdf225da6bce5bece7020f1ee350060e
kernel release: 4.19.325-cip136-st20-perf-g1d8096f7bdf2

Що перевіряє workflow перед компіляцією:
- Bluetooth SCO SLIMbus: LPCM data format і наявність відповідного enum.
- Наявні в цільовому дереві Kaite-сумісні CSVoice та Voice_Tx Mixer controls/routes.
  Перевірка забороняє створювати дублікати цих контролів.
- YSL GPIO139: device-tree property, active/suspend pinctrl, PA helper,
  delayed work, DAPM SPK PA register.

Кеш компіляції:
- Kbuild output зберігається в build-config/out-ysl-4.19.
- Кеш відновлюється за точними шляхами config/patch/build script.
- Після успішного створення Image.gz-dtb кеш зберігається ДО збірки модулів
  та пакування ZIP. Якщо модулі або пакування завершаться помилкою,
  готові об'єкти ядра все одно залишаться в кеші.
- Після першої успішної компіляції наступні збірки з незміненими входами
  мають продовжуватися інкрементально. Якщо скасувати першу компіляцію
  до створення Image.gz-dtb і збереження кешу, кеш не буде створений.

Результати:
- YSL-Image-gz-dtb — ранній артефакт ядра.
- YSL-4.19-Patched-Kernel — зібране ядро, модулі, Recovery ZIP і SHA256SUMS.

Тип ZIP:
YSL_Kaite_4.19.325_Recovery_Flashable.zip — AnyKernel3 ZIP для встановлення
через Recovery. Це НЕ Magisk Manager module і його не потрібно встановлювати
через вкладку Modules у Magisk. Сумісність із поточним Magisk/boot ramdisk
має бути підтверджена окремою перевіркою шаблону перед прошиванням.

Не прошивати ZIP, доки збірка не завершиться успішно, а архів і його SHA256
не будуть перевірені.
