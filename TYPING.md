# Типізація: базова лінія та підсумок

## Базова лінія

Перший прогін `mypy --strict src tests` на коді після ПР4 (без жодних змін):

```
Found 29 errors in 7 files (checked 17 source files)
```

| Код правила | Кількість | Причина |
|-------------|-----------|---------|
| `no-untyped-def` | 16 | функції (переважно тести) без анотацій |
| `no-untyped-call` | 7 | виклик неанотованої допоміжної функції `make` |
| `type-arg` | 5 | `dict` без параметрів типу в сигнатурах |
| `arg-type` | 1 | `batched` приймав лише `Iterable[Listing]` |

`mypy src` у м'якому режимі (без strict) на цьому ж коді давав 0 помилок — анотованих функцій було достатньо, а неанотовані
просто не перевірялись. Це і є ілюстрація того, що анотації без strict не дають гарантій.

## Етапи вмикання

| Етап | Налаштування | Результат |
|------|--------------|-----------|
| Базовий | `[tool.mypy]` без strict | 0 помилок (неанотоване не перевірялось) |
| Домен і джерела | анотації `Listing`, `ListingIn`, `read_rows*` | виправлено `type-arg`, додано `dict[str, Any]` |
| Повний strict | `strict = true`, плагін `pydantic.mypy` | 0 помилок у `src` та `tests` |

## Підсумок

```
mypy src tests
Success: no issues found in 22 source files
```

| Було | Стало |
|------|-------|
| 29 помилок у 7 файлах | 0 помилок у 22 файлах |

## Де `Any` лишився свідомо

- `sources/json_file.py`: `read_rows` та `read_rows_jsonl` повертають `dict[str, Any]` — структура рядка стає відомою
  лише після валідації моделлю `ListingIn` (з коментарем-поясненням у коді).
- `services/pipeline.py`: `parse_all` та `read_source` приймають `dict[str, Any]` — це той самий сирий рядок від джерела.

## Де є `# type: ignore`

- `tests/domain/test_models.py`: `listing.price = 5000  # type: ignore[misc]` — тест навмисно змінює поле незмінної моделі,
  щоб перевірити `FrozenInstanceError`; код правила вказано.

## Перевірки

`mypy` входить до перехоплювачів pre-commit (`.pre-commit-config.yaml`) та до CI (`.github/workflows/ci.yml`).
