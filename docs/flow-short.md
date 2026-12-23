# Флоуът накратко

Какво прави всяка част и какво се вижда на екрана. Подробностите са във [flow.md](flow.md).

```
API + диспечер  -->  симулатор  -->  consumer  -->  базите
 дава задача         печата          записва
```

Готови данни за проба, 5 принтера и 20 задачи: `.venv\Scripts\python -m app.seed`

## 1. API и диспечер

Диспечерът е част от API-то. Дава чакащите задачи на свободните принтери: `queued` става `assigned`.

```powershell
docker compose logs -f api
```

| Ред в лога | Какво значи |
|---|---|
| `"POST /jobs HTTP/1.1" 201 Created` | Създадена е задача |
| `"POST /dispatch HTTP/1.1" 200 OK` | Ръчен рунд. Кой какво е получил, пише в отговора, не в лога |
| `Auto dispatch: job 7 goes to printer 1` | Автоматичният рунд даде задача 7 на принтер 1 |
| `Could not send all jobs to the printers` | RabbitMQ не отговаря. Неизпратените задачи пак са `queued` |

Всяка заявка към API-то е един ред. `200` и `201` значат успех, `4xx` грешна заявка, `5xx` проблем в сървъра.

## 2. Симулатор

Играе принтерите: взима задачата, „печата“ и съобщава докъде е стигнал.

```powershell
.venv\Scripts\python -m simulator 1 2 3
```

| Ред на екрана | Какво значи |
|---|---|
| `Printer 1: waiting for jobs` | Чака задача |
| `Printer 1: job 7 started, 0%` | Започна да печата |
| `Printer 1: job 7 progress, 25%` | Още печата. Същото има и при 50% и 75% |
| `Printer 1: job 7 completed, 100%` | Готово |
| `Printer 1: job 7 failed, 50%` | Печатът се провали |

## 3. Consumer

Чете какво съобщават принтерите и го записва. Статусите отиват в PostgreSQL, температурите в MongoDB.

```powershell
docker compose logs -f consumer
```

| Ред в лога | Какво значи |
|---|---|
| `Waiting for messages in printer.events` | Пуснат е и чака |
| `Job 7: started on printer 1 (attempt 1 of 3), now it is printing` | Задачата вече е `printing` |
| `Job 7: completed on printer 1 (attempt 1 of 3), now it is completed` | Готова е, принтерът е свободен |
| `Job 7: failed on printer 1 (attempt 1 of 3), now it is queued` | Провал. Задачата чака нов опит, а принтерът е в `error` |
| `Job 7: failed on printer 1 (attempt 3 of 3), now it is failed` | Трети провал. Повече не се опитва |

За прогреса и температурите не пише нищо. Това е нормално.

## Един печат, ред по ред

| | API | Симулатор | Consumer | Задача |
|---|---|---|---|---|
| 1 | `POST /jobs` | | | `queued` |
| 2 | `job 7 goes to printer 1` | | | `assigned` |
| 3 | | `job 7 started, 0%` | `now it is printing` | `printing` |
| 4 | | `job 7 progress, 25%` ... `75%` | | `printing` |
| 5 | | `job 7 completed, 100%` | `now it is completed` | `completed` |

Редът в API на стъпка 2 се вижда само при автоматичното разпределяне.
При провал принтерът остава в `error`. Върни го с `PATCH /printers/1` и `{"status": "idle"}`.
