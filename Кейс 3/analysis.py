import csv
import io
import random
import re
import statistics
import sys
import zipfile
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

OUT = Path(__file__).resolve().parent
DB = Path(sys.argv[1]) if len(sys.argv) > 1 else OUT / 'db'
csv.field_size_limit(10_000_000)

def read_table(name):
    schema = DB / 'db_structure' / (name + '.csv')
    columns = schema.read_text(encoding='utf-8-sig').splitlines()[0].split(';')

    with (DB / (name + '.csv')).open(encoding='utf-8-sig', newline='') as f:
        yield from csv.DictReader(f, fieldnames=columns, delimiter=';')

def save(name, columns, rows):
    with (OUT / name).open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.writer(f, delimiter=';')
        writer.writerow(columns)
        writer.writerows(rows)

orders = list(read_table('orders'))
paid, trial = {}, {}
trial_counts = Counter()

for order in orders:
    if order['status'] != 'paid':
        continue

    uid, moment = (order['user_id'], datetime.fromisoformat(order['created_at']))

    if order['trial'] == 't':
        trial_counts[uid] += 1
        trial[uid] = min(trial.get(uid, moment), moment)
    elif order['trial'] == 'f' and float(order['amount']) > 0:
        paid[uid] = min(paid.get(uid, moment), moment)

users = 0
no_trial = 0
matched_buyers = 0

for user in read_table('users'):
    users += 1
    uid = user['id']

    if uid in paid:
        matched_buyers += 1
        if uid not in trial and (not user['trial_used_at']):
            no_trial += 1

assert matched_buyers == len(paid), 'Не все покупатели найдены в users'
delays = [
    (time - trial[uid]).total_seconds() / 86400
    for uid, time in paid.items()
    if uid in trial and time >= trial[uid]
]
day3to4 = sum((3 <= days <= 4 for days in delays))
last_order = max((datetime.fromisoformat(o['created_at']) for o in orders))
mature_trials = [
    uid
    for uid, time in trial.items()
    if time <= last_order - timedelta(days=30)
]
converted = sum(
    uid in paid and trial[uid] <= paid[uid] <= trial[uid] + timedelta(days=30)
    for uid in mature_trials
)
repeated = sum((n > 1 for n in trial_counts.values()))

save(
    '1_Покупки.csv',
    ['Показатель', 'Количество', 'Что означает'],
    [
        ['Аккаунты', users, 'Все строки users; включают гостей'],
        ['Покупатели', len(paid), 'Есть paid-заказ с trial=f и суммой больше нуля'],
        ['Покупатели без признаков триала', no_trial, 'Нет paid-trial и нет trial_used_at'],
        [
            'Первая покупка после оплаченного триала',
            len(delays),
            'Дата первого обычного заказа не раньше триала',
        ],
        [
            'Остальные покупатели',
            len(paid) - no_trial - len(delays),
            'Покупка до триала либо другое свидетельство триала',
        ],
    ],
)

save(
    '2_Триал.csv',
    ['Показатель', 'Значение', 'Что означает'],
    [
        ['Пользователи с оплаченным триалом', len(trial), 'Уникальные user_id'],
        [
            'Медиана дней от триала до покупки',
            round(statistics.median(delays), 3),
            'Только покупатели после триала',
        ],
        ['Покупки через 72–96 часов', day3to4, 'Из пользователей с первой покупкой после триала'],
        [
            'Триалы с 30 днями наблюдения',
            len(mature_trials),
            'Старт не позднее чем за 30 дней до последнего заказа',
        ],
        [
            'Из них купили в течение 30 дней',
            converted,
            'Первая обычная покупка после старта триала',
        ],
        [
            'Аккаунты с повторным оплаченным триалом',
            repeated,
            'Более одного paid-заказа с trial=t; не доказательство обмана',
        ],
    ],
)

selected = [
    o for o in orders
    if o['provider_id'] == '2'
    and o['trial'] == 'f'
    and o['pre_payment'] == 'f'
]
statuses = Counter((o['status'] for o in selected))
old_pending = sum(
    o['status'] == 'pending'
    and datetime.fromisoformat(o['created_at']) < last_order - timedelta(days=7)
    for o in selected
)

save(
    '3_Оплата.csv',
    ['Показатель', 'Количество', 'Что означает'],
    [
        ['Все выбранные заказы', len(selected), 'provider_id=2; trial=f; pre_payment=f'],
        ['Оплачены', statuses['paid'], 'status=paid'],
        ['Неуспешные', statuses['failed'], 'status=failed; причина здесь неизвестна'],
        ['Ожидают завершения', statuses['pending'], 'status=pending'],
        [
            'Ожидают более 7 дней',
            old_pending,
            'Возраст относительно даты последнего заказа в выгрузке',
        ],
    ],
)

patterns = {
    'Отключение по лимиту': b'Realtime disconnect received[^\\n]*trafficLimitReached',
    'Ошибка получения конфигурации 400': b'Error getting server config:[^\\n]*status=400',
    'Ошибка при возврате в приложение': b'Exception occurred on app resumed',
}
counts = Counter()
log_users = set()

with zipfile.ZipFile(DB / 'logs.zip') as outer:
    archives = [f for f in outer.infolist() if f.filename.endswith('.zip')]
    sample = sorted(
        random.Random(42).sample(archives, min(60, len(archives))),
        key=lambda f: f.filename,
    )

    for item in sample:
        found = set()
        log_users.add(item.filename.split('/')[1])

        with zipfile.ZipFile(io.BytesIO(outer.read(item))) as inner:
            for file in inner.infolist():
                if file.is_dir() or file.filename.lower() in (
                    'vpn_access_log.txt', 'vpn_error_log.txt'
                ):
                    continue
                if not file.filename.lower().endswith(('.txt', '.log', '.json')):
                    continue

                data = inner.read(file)

                for name, pattern in patterns.items():
                    if name not in found and re.search(pattern, data):
                        found.add(name)

        counts.update(found)

save(
    '4_Ошибки.csv',
    ['Сообщение', 'Архивов с сообщением', 'Проверено архивов'],
    [(name, counts[name], len(sample)) for name in patterns],
)

print(f"Покупателей: {len(paid)}. Без признаков триала: {no_trial}.")
print(f"Медиана от триала до покупки: {statistics.median(delays):.3f} дня.")
print(f"Проверено архивов с логами: {len(sample)}.")
