# Целият път на една задача

Този файл е за припомняне: какво се пуска, какво се вижда на екрана и защо.
Как точно `/dispatch` избира принтер е описано отделно в [dispatch.md](dispatch.md).
Кратък вариант само с това, което се вижда в логовете: [flow-short.md](flow-short.md).

## Накратко

```
      POST /jobs, POST /dispatch
                 |
                 v
              [ API ] ---- "печатай задача 7" ----> опашка printer.14
                 |                                        |
                 v                                        v
            PostgreSQL                              [ симулатор ]
                 ^                                        |
                 |                                        v
MongoDB <- [ consumer ] <------ "започнах", "50%", "готово" ---- опашка printer.events
                                 температури -------- опашка printer.telemetry
```

Програмите не се викат една друга. Говорят си само през RabbitMQ и базите.

| Програма | Какво прави | Чете от | Пише в |
|---|---|---|---|
| API | Приема задачи и ги разпределя, показва телеметрията и статистиката | PostgreSQL, MongoDB | PostgreSQL, `printer.<id>` |
| Симулатор | Играе принтерите | `printer.<id>` | `printer.events`, `printer.telemetry` |
| Consumer | Записва какво се е случило | `printer.events`, `printer.telemetry` | PostgreSQL, MongoDB |

## Как се пуска

1. Базите, RabbitMQ, API-то и consumer-ът:

   ```powershell
   docker compose up -d
   ```

2. Симулаторът, в отделен терминал. Числата са `id`-тата на принтерите. Спира се с `Ctrl+C`:

   ```powershell
   .venv\Scripts\python -m simulator 14
   ```

3. Какво пише consumer-ът, в още един терминал. Тук `Ctrl+C` спира само гледането, не и consumer-а:

   ```powershell
   docker compose logs -f consumer
   ```

Редът няма значение: ако някоя програма още не е пусната, съобщенията я чакат в опашката.

Докато променяш кода на consumer-а, е по-удобно да го пускаш без Docker. Първо спри този в Docker,
защото трябва да работи само един, иначе новините може да се запишат в грешен ред:

```powershell
docker compose stop consumer
.venv\Scripts\python -m consumer
```

Една минута от задачата се печата за една секунда. За по-бавен печат, преди да пуснеш симулатора:

```powershell
$env:SIMULATOR_SECONDS_PER_MINUTE = "5"
```

След промяна в кода на симулатора го спри и пусни пак. За промяна в API-то или consumer-а трябва
`docker compose up --build -d`, защото Docker работи с копие на кода.

## Демонстрация с готови данни

1. Добави 5 принтера и 20 чакащи задачи. Скриптът само добавя: нищо твое не се променя и не се
   трие, а второ пускане не добавя нищо.

   ```powershell
   .venv\Scripts\python -m app.seed
   ```

2. Накрая той показва командата за симулатора с `id`-тата на **всички** принтери. Пусни я в отделен
   терминал, например:

   ```powershell
   .venv\Scripts\python -m simulator 1 2 3 4 5
   ```

3. Включи автоматичното разпределяне с `POST /dispatch/auto/start`.
4. Гледай как `queued` намалява, а `completed` расте: http://localhost:8000/stats

Задачите са от 10 до 60 минути, тоест от 10 до 60 секунди. Ако печат се провали, принтерът остава в
`error` и трябва да го върнеш с `PATCH`. За ABS принтерът е само един и докато е в `error`, тези
задачи чакат. За демонстрация без провали, преди да пуснеш симулатора:

```powershell
$env:SIMULATOR_FAILURE_RATE = "0"
```

## Полезни команди

| Команда | Какво прави |
|---|---|
| `docker compose ps` | Кои услуги работят |
| `docker compose logs -f consumer` | Логовете на consumer-а на живо |
| `docker compose logs -f api` | Логовете на API-то на живо |
| `docker compose logs -f api consumer` | Двете заедно |
| `docker compose logs -f --tail 0 api consumer` | Двете заедно, само новите редове |
| `.venv\Scripts\python -m app.seed` | Добавя 5 принтера и 20 задачи за демонстрация |
| `.venv\Scripts\python -m simulator 1 2 3` | Симулатор за принтери 1, 2 и 3 |
| `.venv\Scripts\python -m simulator (1..5)` | Симулатор за принтери от 1 до 5 (само в PowerShell) |

### Започване с чисти бази

Първата команда изтрива **завинаги** всички данни в PostgreSQL, MongoDB и RabbitMQ:

```powershell
docker compose down -v
docker compose up --build -d
docker compose exec api alembic upgrade head
```

Последната създава таблиците. Без нея `/printers` и `/jobs` дават грешка.

### Разглеждане на MongoDB

В MongoDB Compass се свържи с `mongodb://printfarm:printfarm@localhost:27017/?authSource=admin` и отвори
базата `printfarm`, колекция `telemetry`. За най-новите отгоре: **Options**, в **Sort** напиши
`{"ts": -1}` и натисни **Find**.

## Успешен печат, стъпка по стъпка

Пример: задача 7 отива на принтер 14.

| Какво става | Терминал на симулатора | Лог на consumer-а | Задача | Принтер |
|---|---|---|---|---|
| `POST /jobs` | | | `queued` | `idle` |
| `POST /dispatch` | | | `assigned` | `idle` |
| Печатът започва | `job 7 started, 0%` | `Job 7: started ... now it is printing` | `printing` | `printing` |
| 25, 50, 75% | `job 7 progress, 25%` | нищо | `printing` | `printing` |
| Печатът свършва | `job 7 completed, 100%` | `Job 7: completed ... now it is completed` | `completed` | `idle` |

**Защо consumer-ът мълчи при 25, 50 и 75%?** Той пише ред само когато промени нещо в
PostgreSQL. При прогрес статусът остава `printing`, затова няма какво да запише.

## Какво се вижда в RabbitMQ

http://localhost:15672, **Queues and Streams**:

- **Ready**: съобщения, които чакат някой да ги вземе.
- **Unacked**: съобщения, които някой е взел, но още не е потвърдил с `ack()`.

| Опашка | Докато печата | След края |
|---|---|---|
| `printer.14` | Ready 0, Unacked 1 | 0 и 0 |
| `printer.events` | почти винаги 0 | 0 |
| `printer.telemetry` | почти винаги 0 | 0 |

**Защо `printer.14` има Unacked 1?** Принтерът потвърждава чак когато свърши. Ако симулаторът
спре по средата, RabbitMQ връща съобщението в опашката и печатът започва отначало.

**Защо `printer.events` е празна?** Consumer-ът взима всяка новина веднага, записва я и я
потвърждава, а RabbitMQ я изтрива. Ако спреш consumer-а, Ready започва да расте. Като го пуснеш
пак, той прочита всичко натрупано.

**Защо Get Messages не показва нищо?** Показва само съобщенията в Ready.

## Телеметрия

Докато печата, принтерът праща и измервания на около 2 секунди в отделна опашка, `printer.telemetry`:

```json
{"printer_id": 14, "job_id": 7, "ts": "2026-12-23T11:20:04Z", "nozzle_temp": 214.6, "bed_temp": 60.2, "progress": 12}
```

| | Новина (`printer.events`) | Измерване (`printer.telemetry`) |
|---|---|---|
| Кога | Когато нещо се случи | На около 2 секунди |
| Колко са за един печат | До 5 | Десетки или стотици |
| Къде се записва | PostgreSQL | MongoDB, колекция `telemetry` |
| Променя ли задачата | Да | Не, само се пази за история и графики |

Опашките са две, за да не чака важна новина като `completed` зад стотици измервания.
Consumer-ът чете двете опашки едновременно. За измерванията не пише нищо в лога.

Най-лесно се вижда през API-то. Последните 3 измервания на принтер 14, най-новото е първо:

```
GET http://localhost:8000/printers/14/telemetry?limit=3
```

- Без `limit` връща последните 50, най-много може 100.
- Ако принтерът съществува, но още не е печатал, връща празен списък `[]`.
- Ако няма такъв принтер, връща 404. За това API-то първо проверява в PostgreSQL, после чете от MongoDB.

Последните 3 измервания от всички принтери, направо от MongoDB:

```powershell
docker compose exec mongo mongosh "mongodb://printfarm:printfarm@localhost:27017/printfarm?authSource=admin" --quiet --eval "db.telemetry.find().sort({ts: -1}).limit(3)"
```

## Статистика

`GET http://localhost:8000/stats` показва състоянието в момента. Например:

```json
{
  "printers_total": 3,
  "printers_busy_percent": 33,
  "printers": {"idle": 1, "printing": 1, "error": 1, "offline": 0},
  "jobs_total": 4,
  "jobs": {"queued": 1, "assigned": 0, "printing": 0, "completed": 2, "failed": 1, "cancelled": 0}
}
```

- `printers_busy_percent` е каква част от **всички** принтери печата сега, включително тези в
  `error` и `offline`. Тук печата 1 от 3, затова е 33.
- Принтер с `assigned` задача още не печата, затова не се брои за зает.
- В `failed` влизат само задачите, които са се провалили окончателно, след 3-тия опит. Задача,
  която чака нов опит, е в `queued`.

Всичко се брои от PostgreSQL при всяка заявка. Нищо не се записва.

## Кога един принтер е свободен

`/dispatch` гледа само PostgreSQL. Трябва да са изпълнени и двете условия:

1. Принтерът е `idle`.
2. Няма задача, която е `assigned` или `printing`.

При `completed` consumer-ът променя задачата и принтера заедно, затова принтерът се освобождава.
Ако consumer-ът не работи, задачата остава активна и принтерът изглежда зает, дори да е свършил.

Свободният принтер не взима сам нова задача. Дава му я следващият рунд на `/dispatch`:

- **ръчно**, когато извикаш `POST /dispatch`
- **автоматично**, на всеки 2 секунди, след `POST /dispatch/auto/start`. Спира се с
  `POST /dispatch/auto/stop`.

Автоматичното разпределяне дава задачи на **всички** свободни принтери. Затова пусни симулатора
за всички тях, иначе задачата остава `assigned` и чака.

## Провален печат

Около 1 от 10 печата се проваля нарочно. `attempts` брои колко пъти задачата е започвала.

| | Задача | Принтер |
|---|---|---|
| Провал на 1-ви или 2-ри опит | пак `queued`, без принтер | `error` |
| Провал на 3-ти опит | `failed`, вече не се опитва | `error` |

- Следващият рунд, ръчен или автоматичен, дава задачата на друг свободен принтер.
- Принтер в `error` не получава задачи, докато не го „поправиш“ с `PATCH /printers/14` и
  `{"status": "idle"}`.

За да видиш провал със сигурност, преди да пуснеш симулатора:

```powershell
$env:SIMULATOR_FAILURE_RATE = "1"
```

`1` значи „винаги се проваля“, `0` значи „никога“. Настройката важи само за този терминал.

## Ако нещо не става

| Какво виждаш | Вероятна причина |
|---|---|
| Задачата стои `assigned` | Симулаторът не е пуснат за този принтер |
| Симулаторът свърши, но задачата не е `completed` | Consumer-ът не работи. Виж `docker compose ps` и `docker compose logs consumer` |
| `/dispatch` не дава задача на принтера | Той е `error` или `offline`, има активна задача, или материалът или филаментът не стигат |
| Consumer-ът пише `skipped old event` | Дошла е новина за задача, която вече не е активна. Това е нормално |

## Кой файл за какво отговаря

| Файл | Роля |
|---|---|
| `app/services/auto_dispatch.py` | Пуска рунд на всеки 2 секунди, когато е включено |
| `app/services/dispatch_round.py` | Разпределя задачите и ги праща |
| `app/messaging/commands.py` | Съобщенията от API-то към принтерите |
| `app/messaging/events.py` | Новините и телеметрията от принтерите |
| `simulator/printer.py` | Един симулиран принтер |
| `consumer/runner.py` | Чете двете опашки и подава всяко съобщение за запис |
| `consumer/events.py` | `save_event()` записва новините в PostgreSQL |
| `consumer/telemetry.py` | `save_telemetry()` записва измерванията в MongoDB |
| `app/seed.py` | Демо данните: 5 принтера и 20 задачи |
| `app/api/stats.py` | Брои принтерите и задачите по статус |
| `app/db/mongo.py` | Връзката с MongoDB |
| `app/api/printers.py` | Принтерите, и `get_telemetry()`, която чете измерванията от MongoDB |
