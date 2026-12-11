# NanoVideoBanano Skill (`nanovideobananoskill`)

[English](README.md) | [Русский](README_ru.md)

Скилл для **Google Antigravity**, который превращает любую историю или диалог в **динамичный 60fps 2.5D-анимированный видеоролик** со сменой кадров под каждое ключевое слово, **локальными 2.5D Depth-картами (`Depth-Anything-V2-Small` ONNX)**, **саунд-дизайном переходов (CC0 SFX)**, **бесшовной одно- или многоголосой озвучкой**, **6 стилями субтитров + хук-заголовком**, **единой цветокоррекцией**, **быстрым Draft 540p превью + многопоточным финалом 60fps** и **локальным Studio Web UI**.

## Возможности

- **Смена кадров под ключевые слова (1.5–2.5 сек на кадр):** история озвучивается целиком (`continuous`), а склейки автоматически подгоняются под `trigger_word` (темп `dynamic`, `hyper`, `chill`).
- **Локальный 2.5D-объём без расхода лимита Nano Banana 3:** главные планы строятся из 3–4 нативных RGBA-слоёв, а для быстрых 1-слойных кадров `depth_engine.py` строит карту глубины через `Depth-Anything-V2-Small` ONNX на CPU и даёт честный 3D-параллакс (`cv2.remap`) — экономия квоты в 3–4 раза.
- **Автоматический саунд-дизайн переходов (`sfx_engine.py`, CC0):** стерео-`whoosh` на `whip_*`, мягкий райзер + саб-бас удар на `zoom_punch`, перелив колокольчиков на `light_leak` и акцент хука в начале.
- **Единая цветокоррекция + плёночное зерно (`color_grade.py`):** 6 киношных грейдов (`anime_twilight`, `teal_orange`, `warm_cinema`, `cyber_neon`, `vintage_film`, `bw_noir`) склеивают разные генерации в единый фильм.
- **Многоголосые диалоги + Хук-заголовок:** пиши сценарий с ролями (`Рассказчик: ...`, `Героиня: ...`) со своим голосом и цветом подсветки субтитров на каждую роль, плюс анимированный стартовый заголовок (`cinema_glow`, `glass_badge`, `bold_reel`).
- **Draft 540p (30fps) + многопоточный финал 60fps:** быстрый черновой рендер за секунды для проверки монтажа/звука и ускоренный многоядерный рендер в 1080p 60fps.
- **Мультипровайдерная озвучка + 6 пресетов субтитров:** бесплатно `edge-tts` (по умолчанию), офлайн `kittentts`/`kokoro`/`qwen3-tts`, по ключу `gemini-tts` (`GEMINI_API_KEY`) и `elevenlabs` (`ELEVENLABS_API_KEY`); 6 стилей субтитров + `.srt`/`.ass`.
- **Studio Web UI (`studio_ui.py`):** живое 2.5D-превью, генерация Depth-карт, синхронизация по ключевым словам, прослушивание BGM и SFX, безопасное хранение ключей в `.env.local` и кнопки `Draft 540p` / `Render 60fps`.

## Установка

```bash
git clone https://github.com/hrantm400/nanovideobananoskill.git ~/.gemini/config/skills/nanovideobananoskill
pip install -r ~/.gemini/config/skills/nanovideobananoskill/requirements.txt
```

## Запуск Studio Web UI

```bash
python3 ~/.gemini/config/skills/nanovideobananoskill/scripts/studio_ui.py --project ./nvb-projects/<YYYYMMDD_HHMMSS> --port 8765
```
Открой в браузере `http://127.0.0.1:8765`.
