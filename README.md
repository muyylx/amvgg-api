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

Successful verified checks now publish `updated_at` and `checked_at` even when values are unchanged; `data_updated_at` preserves the last content-change time. A metadata-only commit is expected. The `calculation` object explicitly distinguishes calculation values from display-only Ride Pot fields. Pet `demand_fields` retains the original fields. `demand_forms` and `demand_stars_forms` follow the original calculator, including 2 stars for Decent. `demand` preserves its earlier meaning.

A genuine source deletion can be accepted only after review using `python3 scraper.py --allow-removal CATEGORY:ID` (repeat the option for each ID). The independent category cross-check still runs. All other unexpected deletions remain blocked. The scheduled workflow does not automatically authorize removals.

## Additional publication safeguards

The obsolete values_collector.py is disabled; it cannot write any catalog. Duplicate JSON keys and non-standard numeric constants are rejected during source and prior-snapshot parsing. The final validator enforces the existing Worker schema and display conversion. Price changes of at least 5× (or nonzero-to-zero transitions) cause a second full source collection; stable prices are accepted, not capped. Source metadata is republished on every successful check even when the price-comparison projection excludes timestamps. Missing metadata is not invented. An older per-form timestamp is a source record timestamp, not evidence of an obsolete price. Cross-source metadata comparison is limited to fields explicitly present on both pages. Trade difference regression checks base-unit arithmetic only; original profit-percent UI is not verified.

Currency-only changes also trigger a second fetch. Coordinated moves of 10% or more affecting at least 10% of comparable items (minimum 20 distinct IDs) trigger confirmation. Clock rollback, inconsistent timestamps and dates more than five minutes in the future are rejected. Exact decimal form strings are retained alongside unchanged numeric fields for clients that support decimal arithmetic. The PR workflow generates a temporary candidate from live source and executes the existing original-calculator verifier without pushing values. Unknown pet prices remain blocked by the current numeric Worker contract; a coordinated API/client migration is needed before publishing null pet forms.

## Compact snapshots and safety

Snapshots use lossless compact JSON serialization. `schema_version` and `formula_version` are distinct; API version, price revision and metadata revision are HTTP headers in the proposed Worker. Client clock skew is limited to 120 seconds. Category-level unusual moves trigger a second collection (20% of comparable distinct items, minimum 3, moving 10% or more in the same direction). The second candidate is checked independently; only anomalous values and source consistency must agree, ordinary price movements need not be identical. AMVGG retries a complete snapshot up to three times when calculator and category pages disagree; Frost rate reciprocity is validated.


## Item metadata

`ride_potion_calculation_value` and `ride_potion_calculation_forms` expose the amount before display rounding. For full trade totals, sum prices in Baseless and use the original formatting rule once on the total. The publication verifier compares unrounded values and per-form demand with the original functions on the same candidate.

`canonical_id` links the verified cross-category items in `catalog_crosswalk.json` across sources. Original names, category keys and item IDs stay available for existing clients.
