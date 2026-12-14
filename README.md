# media-copier

Лек контейнер, който копира завършени торенти към Plex библиотека.

- Сканира `/source/tv` и `/source/movies` на всеки `SCAN_INTERVAL` секунди. Всичко друго в `complete/` се игнорира.
- Всеки елемент от първо ниво (файл или папка) е един торент. Готов е, когато размерът му е еднакъв при две поредни сканирания.
- Копира само видео (`mkv mp4 avi m4v ts`) и субтитри (`srt sub ass`), без `sample`.
- Преименуване:
  - `tv/Nocturne.S01E07.2160p...-BTM` → `TV/Nocturne/Season 01/Nocturne S01E07.mkv` (запазва оригиналното разширение)
  - `movies/Dune.Part.Two.2024.2160p...` → `Movies/Dune Part Two (2024)/Dune Part Two (2024).mkv`
  - Субтитрите запазват езиковия таг: `Nocturne S01E07.en.srt`
- Копира в `.partial` и после преименува. Съществуващ целеви файл никога не се презаписва (пише се в лога).
- Копираните елементи се пазят в `/state/copied.txt` (`категория/име<TAB>размер`), така че не се копират повторно.
- Ако след копиране свободното място падне под `MIN_FREE_GB`, елементът се пропуска с предупреждение.
- Няма триене или преместване на файлове.

## Настройки (env)

| Променлива | По подразбиране | |
|---|---|---|
| `SCAN_INTERVAL` | `60` | секунди между сканиранията |
| `MIN_FREE_GB` | `50` | минимално свободно място след копиране |
| `DRY_RUN` | `true` | само логва какво би копирал |
| `TZ` | `Europe/Sofia` | |

## Пускане

```sh
mkdir -p /media/sdb1-usb-Samsung_PSSD_T7_/AppData/media-copier
chown 1000:1000 /media/sdb1-usb-Samsung_PSSD_T7_/AppData/media-copier
docker compose up -d --build
docker logs -f media-copier
```

Прегледай лога в dry-run, после сложи `DRY_RUN=false` и `docker compose up -d`.

## Тестове

```sh
python3 -m unittest discover -s tests -v
```
