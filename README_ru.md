# NanoVideoBanano Skill (`nanovideobananoskill`)

[![CI](https://github.com/hrantm400/nanovideobananoskill/actions/workflows/ci.yml/badge.svg)](https://github.com/hrantm400/nanovideobananoskill/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-ffd54f.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-38bdf8.svg)](pyproject.toml)

[English](README.md) | [Русский](README_ru.md)

Скилл для **Google Antigravity**, который превращает любую историю или диалог в **динамичный 60fps 2.5D-анимированный видеоролик** со сменой кадров под каждое ключевое слово, **локальными 2.5D Depth-картами (`Depth-Anything-V2-Small` ONNX)**, **саунд-дизайном переходов (CC0 SFX)**, **бесшовной одно- или многоголосой озвучкой**, **6 стилями субтитров + хук-заголовком**, **единой цветокоррекцией**, **умной предпроверкой Preflight QA**, **быстрым Draft 540p превью + многопоточным финалом 60fps** и **локальным Studio Web UI**.

![NanoVideoBanano Studio Web UI](assets/studio_ui.png)

---

## Примеры работы

### Динамичный 2.5D-монтаж по ключевым словам + Хук-заголовок + Двухголосые субтитры
![Раскадровка 4 сцен](assets/showcase_keyframes.jpg)

### Локальные Depth-карты `Depth-Anything-V2-Small` ONNX (экономия квоты Nano Banana 3 в 3–4 раза)
![Карты глубины ONNX](assets/showcase_depth_maps.jpg)

### 6 стилей анимированных субтитров + экспорт `.srt` / `.ass`
![6 стилей субтитров](assets/showcase_subtitles.png)

---

## Возможности

- **Смена кадров под ключевые слова (1.5–2.5 сек на кадр):** история озвучивается целиком (`continuous`), а склейки автоматически встают за `0.12s` до нужного `trigger_word` (темп `dynamic`, `hyper`, `chill`).
- **Локальный 2.5D-объём без лишних генераций:** главные планы строятся из 3–4 нативных RGBA-слоёв, а для быстрых 1-слойных перебивок `depth_engine.py` строит карту глубины через `Depth-Anything-V2-Small` ONNX на CPU и даёт настоящий 3D-параллакс (`cv2.remap`).
- **10 кинетических камер и 9 переходов:** `punch_dolly_in/out`, `whip_pan_left/right`, `crane_up/down`, `orbit_left/right`, `cinematic_sweep`, `handheld_alive`; `zoom_punch`, `whip_left/right/up` (с направленным motion blur), `light_leak`, `zoom_fade`, `crossfade`, `dip_black`, `cut`.
- **Саунд-дизайн переходов (`sfx_engine.py`, CC0) + авто-дакинг музыки:** стерео-`whoosh` на `whip_*`, мягкий райзер + саб-бас удар на `zoom_punch`, перелив колокольчиков на `light_leak` и акцент хука, сведённые с 6 встроенными CC0-треками (`sidechaincompress` + `loudnorm`).
- **Мультипровайдерная озвучка + Многоголосые диалоги:** бесплатно `edge-tts` (по умолчанию), офлайн `kittentts`/`kokoro`/`qwen3-tts`, по ключу `gemini-tts` (`GEMINI_API_KEY`) и `elevenlabs` (`ELEVENLABS_API_KEY`). Поддерживает сценарии вида `Рассказчик: ...` / `Героиня: ...` со своим голосом и цветом подсветки субтитров.
- **Умная предпроверка перед рендером (`preflight.py`):** проверяет наличие `ffmpeg`, чётность разрешения, прозрачность RGBA-слоёв, отсутствие `depth_map.png`, несовпавшие `trigger_word`, затянутые кадры, повторы камер и коллизию хука с верхними субтитрами.
- **Draft 540p (30fps) + многопоточный финал 60fps:** быстрый черновик за ~11 секунд и ускоренный многоядерный рендер в 1080p 60fps.
- **Studio Web UI (`studio_ui.py`):** живое 2.5D-превью, генерация Depth-карт, Preflight QA панель, синхронизация по ключевым словам, прослушивание BGM и SFX, безопасное хранение ключей в `.env.local` и кнопки `Draft 540p` / `Render 60fps`.

---

## Установка

### В одну строку (Linux / macOS)
```bash
curl -fsSL https://raw.githubusercontent.com/hrantm400/nanovideobananoskill/main/install.sh | bash
```

### Вручную в Antigravity
```bash
git clone https://github.com/hrantm400/nanovideobananoskill.git ~/.gemini/config/skills/nanovideobananoskill
pip install -r ~/.gemini/config/skills/nanovideobananoskill/requirements.txt
```

### Установка CLI-команд (`nvb-*`)
```bash
pip install -e ~/.gemini/config/skills/nanovideobananoskill
```

---

## CLI-команды и тесты

| Скрипт | CLI-команда | Назначение |
| :--- | :--- | :--- |
| `scripts/init_project.py` | `nvb-init` | Создание проекта и раскадровки |
| `scripts/tts_engine.py` | `nvb-tts` | Озвучка (1 или несколько ролей) и синхронизация по словам |
| `scripts/depth_engine.py` | `nvb-depth` | Локальные карты глубины `Depth-Anything-V2-Small` ONNX |
| `scripts/bgm_engine.py` | `nvb-bgm` | Генерация CC0-музыки или загрузка своего трека |
| `scripts/sfx_engine.py` | `nvb-sfx` | Генерация CC0 SFX под все склейки |
| `scripts/preflight.py` | `nvb-preflight` | Умная предпроверка проекта перед рендером (`--strict`) |
| `scripts/verify_project.py` | `nvb-verify` | Проверка альфа-каналов RGBA и сборка QA-листов |
| `scripts/render_video.py` | `nvb-render` | Рендер `--quality draft` (540p) или `final` (60fps MP4) |
| `scripts/studio_ui.py` | `nvb-studio` | Запуск локальной веб-студии (`127.0.0.1:8765`) |

```bash
pip install -e ".[dev]"
pytest -v
```
