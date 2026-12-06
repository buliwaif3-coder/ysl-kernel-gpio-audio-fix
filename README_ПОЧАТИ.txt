YSL 4.19 — збірка ядра Redmi S2 (ysl)

Репозиторій уже налаштований. НЕ потрібно повторно завантажувати архів,
перезаливати файли або створювати новий репозиторій.

База:
- Kernel source: Mika-Room/mi8953-kernel
- Exact commit: 1d8096f7bdf225da6bce5bece7020f1ee350060e
- Kernel release: 4.19.325-cip136-st20-perf-g1d8096f7bdf2
- Reference: робоче Kaite 4.9.337 (архів зібраний із трьох частин і перевірений)

Що підтверджено порівнянням Kaite 4.9 з цільовим 4.19:
1. Bluetooth SCO / SLIMbus
   - У Kaite для SCO 8/16 kHz використовується SLIM_CH_DATAF_LPCM_AUDIO.
   - У базовому 4.19 data format був SLIM_CH_DATAF_NOT_DEFINED для всіх частот.
   - Активний патч переносить точну rate-based умову Kaite, зберігаючи
     4.19 chipset-specific SLIM reset logic і feedback-channel override.
2. Voice routing
   - Цільовий 4.19 уже має Kaite-сумісні CSVoice RX і
     INTERNAL_BT_SCO_TX_Voice у Voice_Tx Mixer.
   - Маршрути RX CSVoice -> CS-VOICE_DL1 та TX Voice_Tx Mixer ->
     INT_BT_SCO_TX уже присутні.
   - Тому додаткові Voice_Tx Mixer / CSVoice alias-и НЕ додаються:
     це створило б дублікати або неправильне з'єднання з VOICEMMODE1_UL.
3. Зовнішній динамік YSL
   - GPIO139, qcom,spk_ext_pa, active/suspend pinctrl, helper,
     Kbuild link та delayed-work initialization уже є в цільовому дереві.
   - Активний патч повертає Kaite DAPM-поведінку: SPK PA використовує
     MSM89XX_PMIC_ANALOG_SPKR_DRV_CTL bit 7, а PA shutdown відбувається
     на PRE_PMD, а не після вимкнення шляху.

Перед компіляцією workflow запускає scripts/verify_ysl_audio_wiring.sh.
Перевірка підтверджує SCO format, наявність Kaite voice routes без дублікатів,
GPIO139/DAPM інтеграцію та правильність AnyKernel3 template.

Кеш компіляції:
- Kbuild output зберігається в build-config/out-ysl-4.19.
- Ключ кешу враховує правильні шляхи config, patch і build script.
- .config не перезаписується при незмінених build inputs — це зберігає
  інкрементальний стан Kbuild.
- Після успішного створення Image.gz-dtb кеш зберігається ДО збірки модулів
  і пакування ZIP. Якщо пізніші кроки впадуть, об'єкти ядра вже будуть у кеші.
- Push у main запускає збірку лише при зміні patches/** або running-4.19.config.
  Зміни workflow/скриптів не запускають зайву компіляцію; для них лишається
  ручний запуск workflow_dispatch.
- Перша успішна компіляція все одно потребує повного проходу. Якщо скасувати її
  до створення Image.gz-dtb і збереження кешу, кеш не з'явиться.

Magisk і прошивний ZIP:
- YSL_Kaite_4.19.325_Recovery_Flashable.zip — AnyKernel3 ZIP для Recovery,
  НЕ Magisk Manager module.
- Шаблон використовує tools/magiskboot, dump_boot і write_boot: він читає
  наявний boot.img, залишає його ramdisk на місці, перепаковує його з новим
  Image.gz-dtb і записує boot partition. У ramdisk є підтримка Magisk
  .backup/.magisk metadata. Це правильний шлях для збереження Magisk-патченого
  ramdisk; фактичне збереження root ще треба підтвердити тестовим прошиванням
  на YSL.
- Цільовий boot path: /dev/block/bootdevice/by-name/boot; is_slot_device=0.

Артефакти успішної збірки:
- YSL-Image-gz-dtb — ранній Image.gz-dtb.
- YSL-4.19-Patched-Kernel — build output, Recovery ZIP і SHA256SUMS.

Не прошивати нічого, доки збірка не завершиться успішно, архів не пройде
unzip -t, а контрольна сума не буде перевірена.
