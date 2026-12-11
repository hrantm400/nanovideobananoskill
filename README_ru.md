# NanoVideoBanano Skill (`nanovideobananoskill`)

[English](README.md) | [Русский](README_ru.md)

Скилл для **Google Antigravity**, который превращает любую историю или идею в **динамичный 60fps 2.5D-анимированный видеоролик** со сменой кадров под каждое ключевое слово, бесшовной **озвучкой (бесплатной или по API-ключу)**, **6 стилями анимированных субтитров**, **бесплатной CC0-музыкой с автоприглушением под голос** и **собственным локальным Studio Web UI**.

## Возможности

- **Смена кадров под ключевые слова (1.5–2.5 сек на кадр):** история озвучивается целиком одним естественным проходом (`continuous`), а смена сцен автоматически подгоняется под `trigger_word` из речи (пресеты темпа `dynamic`, `hyper`, `chill`).
- **Кинетический 60fps 2.5D-движок:** 10 пресетов движения камеры (`punch_dolly_in`, `punch_dolly_out`, `whip_pan_left`, `whip_pan_right`, `crane_up`, `crane_down`, `orbit_left`, `orbit_right`, `cinematic_sweep`, `handheld_alive`), 9 плавных переходов (`zoom_punch`, `whip_left`, `whip_right`, `whip_up`, `light_leak`, `zoom_fade`, `crossfade`, `dip_black`, `cut`), гибридная глубина слоёв (3–4 RGBA-слоя на главных планах + динамичные 1–2-слойные перебивки) и 5 эффектов частиц (`fairy_motes`, `petals`, `embers`, `stars`, `rain`).
- **Мультипровайдерная озвучка (без привязки к одному движку):**
  - Бесплатно и без ключей: **`edge-tts`** (по умолчанию — естественные RU/EN/JP голоса + точные таймкоды слов `WordBoundary`)
  - Локально офлайн: **`kittentts`**, **`kokoro`**, **`qwen3-tts`**
  - По API-ключу: **`gemini-tts`** (`GEMINI_API_KEY` / AI Studio) и **`elevenlabs`** (`ELEVENLABS_API_KEY`)
- **6 пресетов субтитров + экспорт `.srt` / `.ass`:** `karaoke_pop`, `anime_cinema`, `minimal_glass`, `neon_glow`, `bold_impact`, `typewriter_box` (полная поддержка кириллицы, латиницы и японского).
- **Бесплатная CC0-музыка без лицензионных проблем:** 6 встроенных процедурных треков (`anime_twilight`, `lofi_chill`, `cinematic_epic`, `cyber_synth`, `dark_mystery`, `upbeat_bright`), поддержка своего файла/URL и `gemini-lyria`, плюс автоматический `sidechaincompress` дакинг под речь.
- **Встроенный Studio Web UI:** локальный веб-интерфейс (`scripts/studio_ui.py`) без лишних зависимостей — живое 2.5D-превью, кнопка синхронизации склеек по ключевым словам, переключение субтитров в реальном времени, настройка ключей (`.env.local`), музыки и пересборка видео в один клик.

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
