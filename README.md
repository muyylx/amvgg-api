# amvgg-api

`values.json` содержит текущие значения публичного калькулятора AMVGG в Baseless. Запуск вручную: `python3 scraper.py`. GitHub Actions проверяет AMVGG каждый час на 7-й минуте по UTC и публикует файл после успешной проверки данных.

У питомцев есть стабильный `id`, 12 числовых или пустых значений в `forms` и сведения о каждом значении в `form_sources`. Статус `source` означает прямое поле калькулятора, `calculated` означает результат его формулы, `unknown` соответствует `null`. Поле `estimated_forms` сохранено для совместимости. `base_value` у питомцев соответствует `Normal`. Время в `form_sources` относится к обновлению исходной записи на странице Pets, если найдено совпадающее поле. Корневое `updated_at` относится к публикации снимка.

Поле `ride_potion_forms` содержит 12 цен питомца в режиме Ride Pot. Поле `ride_potion_value` содержит цену предмета или цену формы Normal у питомца в том же режиме. `forms` и `base_value` по-прежнему содержат Baseless.

Для суммы обмена сложите цены в Baseless и примените `ride_potion_value(итог, коэффициент)` из `amvgg_rules.py`. Коэффициент берётся из `currency.units_per_baseless["Ride Potion"]`. Готовые значения Ride Pot в JSON округлены для отображения отдельных предметов. Цена предмета Ride-A-Pet Potion из каталога еды и коэффициент валютного переключателя публикуются отдельно.

При каждом запуске курсы берутся из актуального публичного файла калькулятора. Изменение числового курса поддерживается автоматически, если остальной код совпадает с проверенной версией. При смене формул, нарушении схемы, исчезновении ранее опубликованных ID или потере подтверждённых цен предыдущий JSON сохраняется для проверки.

## Категории

Исходные ключи: `pets` (питомцы), `food` (еда и зелья), `accessories` (одежда питомцев) и `gifts` (подарки). Дополнительно экспортируются `eggs` (яйца), `strollers` (коляски), `vehicles` (транспорт), `toys` (игрушки), `stickers` (наклейки) и `houses` (дома). Каждый раздел имеет свой счётчик в `counts`.

## Сравнение с оригиналом

Для проверки нужны Python 3.10+, Node.js и curl. Начните из корня репозитория.

```sh
reference=$(mktemp -d)
python3 scraper.py --raw-dir "$reference" --output "$reference/values.json"
node tests/verify_calculator.cjs "$reference" "$reference/values.json"
```

Тест сверяет хеши эталонных файлов, запускает функции опубликованного калькулятора локально и сравнивает каждую форму по ID питомца. Дополнительно он сверяет цены остальных предметов, суммы обменов до 18 предметов, валютные коэффициенты, всю таблицу множителей и пограничные случаи округления. Эталонные хеши относятся к проверенной версии калькулятора. Валютный файл может обновляться автоматически при изменении только числовых курсов.

Перед публикацией GitHub Actions собирает кандидат во временной папке и сверяет его с оригинальными функциями AMVGG. Сборщик читает данные из публичной HTML-страницы калькулятора. Состав и поля цен сверяются по ID с отдельной HTML-страницей каждой категории. Если проверка выявит расхождение, новый файл не публикуется. Успешная проверка без изменения цен создаёт коммит метаданных актуальности.

## API freshness and computation contract

Successful verified checks now publish `updated_at` and `checked_at` even when values are unchanged; `data_updated_at` preserves the last content-change time. A metadata-only commit is expected. The `calculation` object explicitly distinguishes calculation values from display-only Ride Pot fields. Pet `demand_fields` exposes original string-valued demand keys without guessing their semantics; `demand` remains unchanged. Do not map Decent to a different label without source verification.

A genuine source deletion can be accepted only after review using `python3 scraper.py --allow-removal CATEGORY:ID` (repeat the option for each ID). The independent category cross-check still runs. All other unexpected deletions remain blocked. The scheduled workflow does not automatically authorize removals.
