# Hopinn Team — LLM Wiki

Публичный репозиторий единственного активного skill для базы знаний Hopinn.

## Состав

- [`skills/llm-wiki`](skills/llm-wiki) — выбор зарегистрированной wiki, query, ingest, lint и контролируемое обновление знаний.

Старые `hopinn-kb` и `hopinn-kb-admin` выведены из эксплуатации. Они не должны устанавливаться или использоваться для текущей базы Hopinn.

## Установка в Codex

Попросите Codex:

```text
Установи skill llm-wiki из
https://github.com/dasmirnov-git/hopinn_team/tree/main/skills/llm-wiki
```

Или установите вручную:

```bash
git clone https://github.com/dasmirnov-git/hopinn_team.git
mkdir -p ~/.codex/skills/llm-wiki
cp -R hopinn_team/skills/llm-wiki/. ~/.codex/skills/llm-wiki/
```

После установки откройте новую задачу Codex. Содержимое wiki и локальный реестр в этот репозиторий не входят: каждый участник подключает общую папку `Hopinn_llm_wiki` через Google Drive и регистрирует её локальный путь под ID `hopinn`.

## Быстрый вызов

```text
Используй LLM Wiki с ID hopinn. Ответь на вопрос по базе read-only,
покажи использованные wiki-страницы и raw-источники, пробелы отметь явно.
```

Для добавления материала явно просите `ingest`; skill сохранит неизменяемый raw-снимок с provenance и SHA-256, обновит связанные страницы, `index.md` и `log.md`, затем запустит lint.

Подробности реализации: [`skills/llm-wiki/README.md`](skills/llm-wiki/README.md).
