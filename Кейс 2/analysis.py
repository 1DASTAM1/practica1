from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent
df = pd.read_csv(ROOT / 'students.csv').sort_values(['ProcessInstanceId', 'EventIndex'])
groups = df.groupby('ProcessInstanceId')
routes = groups['ActivityName'].agg(tuple)
print('Событий:', len(df), 'Заявок:', len(routes))
print('\nНачала:\n', routes.map(lambda r: r[0]).value_counts())
print('\nОкончания:\n', routes.map(lambda r: r[-1]).value_counts())
print('\n', df.groupby('ActivityName').ProcessInstanceId.agg(['size','nunique']))
completed = routes[routes.map(lambda r: r[-1] == 'Заявка выполнена')]
print('\nАктивности успешных заявок:\n', df[df.ProcessInstanceId.isin(completed.index)].groupby('ActivityName').ProcessInstanceId.nunique())
df['TargetActivity'] = groups.ActivityName.shift(-1)
transitions = df.dropna(subset=['TargetActivity']).groupby(['ActivityName','TargetActivity']).size().reset_index(name='Count').rename(columns={'ActivityName':'SourceActivity'})
print('\n', transitions.to_string(index=False))
transitions[['SourceActivity','TargetActivity']].to_csv(ROOT/'student_transitions.csv', index=False)
print('\n', df.groupby(['ActivityName','Result','TargetActivity'], dropna=False).size())
variants = routes.map(' > '.join).value_counts().rename_axis('Route').reset_index(name='NumberOfCases')
variants.insert(0,'Variant',range(1,len(variants)+1))
variants['Share'] = variants.NumberOfCases / len(routes)
print('\n', variants.to_string(index=False), '\n')
variants.to_csv(ROOT/'variants.csv',index=False)

# Вывод идентификатора заявки для каждого варианта маршрута
for row in variants.itertuples():
    print('Пример варианта', row.Variant, routes[routes.map(' > '.join)==row.Route].index[0])

# Исследование зависимости дополнительного согласования от суммы
amount = groups.Amount.first()
extra = completed.map(lambda r: 'Дополнительное согласование' in r)
print('\nМаксимум без дополнительного:', amount.loc[extra[~extra].index].max())
print('Минимум с дополнительным:', amount.loc[extra[extra].index].min())
print('\n', pd.crosstab(amount.loc[completed.index] > 150000, extra)) # 150000 - предполагаемая граница суммы, после которой требуется дополнительное согласование
print('\nЧисло доработок:\n', routes.map(lambda r:r.count('Доработка заявки')).value_counts())