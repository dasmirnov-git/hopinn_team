# hopinn_team

Публичный репозиторий командных скиллов Hopinn.

## Скиллы

| Скилл | Назначение | Статус |
| :--- | :--- | :--- |
| `skills/hopinn-kb` | Пользовательский скилл для proactive-подключения `Hopinn_ai_kb`, чтения канонического контекста, Obsidian-проверок и подготовки пакетов в `90_Входящие`. | draft v1 |
| `skills/hopinn-kb-admin` | Администраторский скилл для разбора входящих, публикации, журналов, Obsidian-профилей и груминга improvement backlog. | draft v1 |

## Инструкция для команды

Пользовательская инструкция для рассылки лежит в [`docs/USER_GUIDE.md`](docs/USER_GUIDE.md).

## Установка в Codex

Попросите агента:

```text
Установи skill hopinn-kb из репозитория https://github.com/dasmirnov-git/hopinn_team
```

Администратору дополнительно:

```text
Установи skill hopinn-kb-admin из репозитория https://github.com/dasmirnov-git/hopinn_team
```

После установки пользовательского скилла скажите:

```text
Настрой работу с базой знаний Hopinn.
```

После настройки скилл должен сам использовать базу на задачах, связанных с Hopinn, Hop-in, Secret Hotels, blind booking, пилотом или TravelLine, даже если пользователь отдельно не просит подключить контекст.
