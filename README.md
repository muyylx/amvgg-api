# amvgg-api

`values.json` содержит текущие значения публичного калькулятора AMVGG в Baseless. Запуск вручную: `python3 scraper.py`. GitHub Actions обновляет файл каждые четыре часа по UTC.

У питомцев есть стабильный `id`, 12 числовых или пустых значений в `forms` и сведения о каждом значении в `form_sources`. Статус `source` означает прямое поле калькулятора, `calculated` означает результат его формулы, `unknown` соответствует `null`. Поле `estimated_forms` сохранено для совместимости. `base_value` у питомцев соответствует `Normal`. Время в `form_sources` относится к обновлению исходной записи на странице Pets, если найдено совпадающее поле. Корневое `updated_at` относится к публикации снимка.

В `currency.units_per_baseless` лежат коэффициенты переключателя калькулятора. Умножайте сумму обмена в Baseless на нужный коэффициент. Калькулятор округляет итог при отображении. Цена предмета Ride-A-Pet Potion из каталога еды и коэффициент валютного переключателя публикуются отдельно.

Сборщик останавливается при смене файлов калькулятора, нарушении схемы, исчезновении ранее опубликованных ID или потере подтверждённых цен. В этих случаях предыдущий JSON сохраняется для проверки.

## Сравнение с оригиналом

Для проверки нужны Python 3.10+, Node.js и curl. Начните из корня репозитория.

```sh
reference=$(mktemp -d)
python3 scraper.py --raw-dir "$reference" --output "$reference/values.json"
curl -fsS https://amvgg.com/_next/static/chunks/7919-b73c5343db844c93.js -o "$reference/7919-b73c5343db844c93.js"
curl -fsS https://amvgg.com/_next/static/chunks/6291-a44a59398c3a7eb8.js -o "$reference/6291-a44a59398c3a7eb8.js"
curl -fsS https://amvgg.com/_next/static/chunks/app/calculator/page-fa566ca64e80328a.js -o "$reference/page-fa566ca64e80328a.js"
node tests/verify_calculator.cjs "$reference" "$reference/values.json"
```

Тест сверяет хеши эталонных файлов, запускает функции опубликованного калькулятора локально и сравнивает каждую форму по ID питомца. Дополнительно он сверяет суммы обменов до 18 предметов и валютные коэффициенты.
