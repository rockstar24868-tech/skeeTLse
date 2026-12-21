# Локальный запуск

1. Установите Python 3.
2. В этой папке запустите: `python start.py` (или двойной клик по `start.bat` на Windows).
3. Откроется http://localhost:8000

## Проверка салюта
- `?fw=salvo` — залп сразу
- `?fw=finale` — новогодний финал
- `?fw=peony|chrysanthemum|willow|palm|crossette|strobe|ring|heart|star|spiral` — один снаряд
- `?q=0|1|2` — зафиксировать качество (0 — слабое, 2 — полное)
Пример: http://localhost:8000/?fw=willow

Звук салюта включается после клика по экрану входа и зависит от ползунка громкости.
Отключить звук салюта: в `index.html` в CONFIG поставьте `fireworksSound: false`.

## Для GitHub Pages
Файлы `index.html`, `moon-texture.jpg`, папка `mp3/` и `steam.json` должны лежать в корне репозитория.