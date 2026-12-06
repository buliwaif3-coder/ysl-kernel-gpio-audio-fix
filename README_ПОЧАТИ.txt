YSL 4.19 — GitHub Actions збірка

ЦЕ НЕ ПРОШИВНИЙ ZIP. Це набір налаштувань, щоб GitHub сам зібрав ядро та
створив Recovery-flashable ZIP.

Що зробити (без команд і без Ubuntu):
1. Відкрий https://github.com/buliwaif3-coder/ysl-kernel-gpio-audio-fix
2. Переконайся, що ти увійшов у свій GitHub-акаунт.
3. Розпакуй цей архів у Windows. Має бути видно README_ПОЧАТИ.txt,
   running-4.19.config, build_ysl_4.19.sh, make_ysl_magisk_flashable_zip.sh,
   папки .github та patches, і ZIP-шаблон AnyKernel.
4. На сторінці репозиторію натисни Add file -> Upload files.
5. Перетягни ВСІ файли й папки з розпакованої папки (не сам зовнішній ZIP)
   у вікно браузера. Важливо зберегти шлях .github/workflows/build-ysl-4.19.yml.
6. Унизу натисни Commit changes (залиш main).
7. Відкрий вкладку Actions. Workflow має стартувати після завантаження.
   Якщо GitHub покаже Enable Actions — натисни Enable.

Далі нічого не компілюй вручну. Після завершення збірки відкрий успішний запуск
у вкладці Actions, унизу знайди Artifacts і завантаж YSL-4.19-Patched-Kernel.
Усередині буде готовий Recovery ZIP та контрольна сума.

Точна базова версія ядра:
Mika-Room/mi8953-kernel @ 1d8096f7bdf225da6bce5bece7020f1ee350060e
Це commit g1d8096f7bdf2, який відповідає суфіксу версії запущеного ядра.

Виправлення:
- Bluetooth SLIMbus: LPCM для SCO 8/16 kHz.
- YSL speaker PA: DAPM SPK PA register bit і PRE_PMD порядок вимкнення.

Не прошивай нічого, доки збірка не завершиться успішно й артефакт не буде
перевірено. Назва ZIP містить Magisk для історичної сумісності назви, але це
AnyKernel3 Recovery ZIP — прошивається через recovery, не встановлюється
як звичайний Magisk Manager module.
