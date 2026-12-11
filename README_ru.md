# NanoVideoBanano Skill (`nanovideobananoskill`)

[English](README.md) | [Русский](README_ru.md)

Скилл для **Google Antigravity**, который превращает любую историю или идею в **многосценный 60fps 2.5D-анимированный видеоролик** на базе слоёв **Nano Banana 3** (нативный RGBA без морфинга), с **озвучкой (бесплатной или по API-ключу)**, **6 стилями анимированных субтитров**, **бесплатной CC0-музыкой с автоприглушением под голос** и **собственным локальным Studio Web UI**.

## Возможности

- **Быстрый диалог перед стартом:** ты даёшь историю или идею, агент задаёт 2–4 коротких вопроса (стиль, формат, озвучка, субтитры, музыка) и собирает раскадровку на 2–6 сцен.
- **Audio-First 60fps 2.5D-параллакс:** сначала генерируется озвучка (длительность каждой сцены подгоняется под реальную речь), затем сцены раскладываются на слои в Nano Banana 3 и рендерятся в 60fps с 3D-камерой (`cinematic_sweep`, `dolly_in`, `dolly_out`, `orbit_left`, `orbit_right`, `gentle_float`), микродвижением, переходами и эффектами (`petals`, `fairy_motes`, `embers`, `stars`, `rain`).
- **Мультипровайдерная озвучка (без привязки к одному движку):**
  - Бесплатно и без ключей: **`edge-tts`** (по умолчанию — естественные RU/EN/JP голоса + точные таймкоды слов)
  - Локально офлайн: **`kittentts`**, **`kokoro`**, **`qwen3-tts`**
  - По API-ключу: **`gemini-tts`** (`GEMINI_API_KEY` / AI Studio) и **`elevenlabs`** (`ELEVENLABS_API_KEY`)
- **6 пресетов субтитров + экспорт `.srt` / `.ass`:** `karaoke_pop`, `anime_cinema`, `minimal_glass`, `neon_glow`, `bold_impact`, `typewriter_box` (полная поддержка кириллицы, латиницы и японского).
- **Бесплатная CC0-музыка без лицензионных проблем:** 6 встроенных процедурных треков (`anime_twilight`, `lofi_chill`, `cinematic_epic`, `cyber_synth`, `dark_mystery`, `upbeat_bright`), поддержка своего файла/URL и `gemini-lyria`, плюс автоматический `sidechaincompress` дакинг под речь.
- **Встроенный Studio Web UI:** локальный веб-интерфейс (`scripts/studio_ui.py`) без лишних зависимостей — живое 2.5D-превью от движения мыши, переключение субтитров в реальном времени, настройка голосов, ключей (`.env.local`), музыки и пересборка видео в один клик.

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
