YSL 4.19 — контрольована збірка ядра Redmi S2 / YSL

Це продовження існуючого репозиторію. Не створювати новий репозиторій,
не завантажувати архіви повторно й не запускати компіляцію вручну з ПК.

Ціль збірки:
- Пристрій: Xiaomi Redmi S2 / Y2, codename ysl
- Ядро: 4.19.325-cip136-st20-perf-g1d8096f7bdf2
- Джерело: Mika-Room/mi8953-kernel
- Зафіксований commit: 1d8096f7bdf225da6bce5bece7020f1ee350060e
- Еталон: робоче Kaite 4.9.337

Відновлені й перевірені вихідні архіви:
- Kaite 4.9: з'єднано kaite-4.9-part-1/2/3.bin; unzip -t пройшов.
  SHA-256: 79bd38f1acebf47ff81accd462201b51e7fff3e3f4d8046190ce00d1e85e8523
- Цільовий 4.19: з'єднано msm-4.19-part-1/2/3.bin; unzip -t пройшов.
  SHA-256: 036046eb93619802f4bbcabdd0c14c5c7654224bc610de0e00b69a6a6d05dd3e
- У GitHub Actions використовується саме зафіксований commit вище. Важливі файли
  патча звірені з цим commit безпосередньо, а не лише з архівним snapshot.

Результати порівняння Kaite 4.9 проти активного дерева 4.19:

1. Bluetooth HFP/SCO / SLIMbus
- У Kaite для SCO 8/16 kHz використовується SLIM_CH_DATAF_LPCM_AUDIO.
- Для A2DP 44.1/48/88.2/96 kHz формат лишається SLIM_CH_DATAF_NOT_DEFINED.
- У базовому 4.19 формат був NOT_DEFINED для всіх частот.
- Патч переносить rate-based умову Kaite, зберігаючи 4.19 chipset-specific SLIM reset
  logic і feedback-channel override.
- Потрібне підтвердження двостороннього звуку дзвінка на самому телефоні.

2. Voice routing
- Активне дерево для MSM8953 — techpack/audio-legacy/asoc.
- У ньому вже є Kaite-сумісні bt_sco_rx_voice_mixer_controls,
  INTERNAL_BT_SCO_TX_Voice, Voice_Tx Mixer і маршрути CSVoice RX/TX.
- Контрольні масиви та ключові DAPM routes збігаються з Kaite.
- Дублікати Voice_Tx Mixer / CSVoice alias-и НЕ додаються.
- Старий 13-КБ COMPLETE.patch спрямований у techpack/audio/asoc, а не в активне
  для YSL дерево audio-legacy; його не накладати.

3. Зовнішній динамік / GPIO139
- GPIO139, qcom,spk_ext_pa, pinctrl active/suspend, helper,
  Kbuild link і delayed-work initialization уже є в активному дереві 4.19.
- У Kaite SPK PA використовує MSM89XX_PMIC_ANALOG_SPKR_DRV_CTL bit 7;
  патч повертає цю конфігурацію.
- У Kaite LINEOUT PA використовує MSM89XX_PMIC_ANALOG_RX_LO_EN_CTL bit 6
  і PRE_PMD shutdown. У базовому 4.19 стояли bit 5 та POST_PMD.
- Патч виправляє обидві відмінності: bit 6 і PRE_PMD, щоб зовнішній PA
  вимикався до вимкнення DAPM-шляху.
- Потрібне підтвердження роботи динаміка з вимкненим екраном на телефоні.

Поточний патч:
- patches/YSL_4.19_Kaite_active_branch_candidate.patch
- SHA-256 після перевірки: fe1309736f3268d0a603ecb576550724cfedfaa914e72316a2a2c287e38e8456
- Перед компіляцією workflow перевіряє точний source commit, git apply --check,
  git diff --check і scripts/verify_ysl_audio_wiring.sh.

Кеш компіляції:
- Kbuild output: out-ysl-4.19
- GitHub Actions відновлює кеш за source commit + config + patch + build script.
- Після успішного Image.gz-dtb кеш зберігається ДО збірки модулів і пакування ZIP.
- Якщо кешу ще немає, перша виправлена компіляція буде повною. Після збереження
  кешу наступні збірки мають бути інкрементальними.
- Не скасовувати workflow після появи Image.gz-dtb, доки не побачимо, що кеш
  збережений і фінальні кроки завершилися.

Артефакти:
- YSL-Image-gz-dtb-INTERMEDIATE-NOT-FLASHABLE — лише проміжний образ;
  його не можна пакувати чи прошивати окремо.
- YSL-4.19-Patched-Kernel — фінальний build output, Recovery ZIP і SHA256SUMS.
- Пакувальник приймає тільки повний ysl-4.19.325-build-output.zip з Image.gz-dtb,
  kernel.config, System.map, BUILD_INFO.txt і modules_install. Передати йому
  окремий Image.gz-dtb тепер неможливо.

Magisk / Recovery ZIP:
- Результат — AnyKernel3 Recovery-flashable ZIP, не Magisk Manager module.
- Device guard обмежує інсталятор пристроєм ysl.
- Ціль: /dev/block/bootdevice/by-name/boot; is_slot_device=0.
- AnyKernel3 використовує magiskboot, dump_boot і write_boot, перепаковує
  існуючий boot ramdisk і підтримує .backup/.magisk metadata.
- do.modules=0: змінені Bluetooth SLIM та SDM450 audio шляхи збираються built-in;
  ZIP не чіпає модулі ROM.
- Збереження Magisk root треба остаточно підтвердити після прошивки на YSL.

Важливо:
- Старий Image.gz-dtb із запуску #8 не використовується: він не містить останньої
  корекції LINEOUT PA bit 6.
- Старий workflow, який пакував уже готовий образ без повної повторної збірки,
  видалений, щоб не створювати ZIP зі застарілим ядром.
- Не прошивати збірку до успішного завершення повного workflow, перевірки ZIP,
  SHA-256 і подальшого тесту на пристрої.
