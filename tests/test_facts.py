from decimal import Decimal
from enterprise_query.contracts import QueryPlan, QueryResult


def test_decimal_zero_null_and_provenance():
    from enterprise_query.facts import build_answer
    p = QueryPlan(metric_ids=['aov'],time_range={'start':'2018-07-01','end':'2018-08-01'})
    r = QueryResult(query_id='q1',sql='SELECT ...',parameters=[],columns=['gmv'],column_types=['246'],rows=[{'gmv':Decimal('242'),'delivered_order_count':3,'population_count':3}],row_count=1,truncated=False,elapsed_ms=1,dataset_id='synthetic-v1',result_hash='a'*64)
    a = build_answer(p,[r])
    assert a.facts[0].value == Decimal('242')/3
    assert a.facts[0].display == '80.67 BRL'
    assert 'q1' in a.facts[0].result_reference[0]
    r.rows=[{'gmv':None,'delivered_order_count':0,'population_count':0}]
    assert build_answer(p,[r]).status == 'empty'


def result(query_id, rows):
    return QueryResult(query_id=query_id,sql='SELECT ...',parameters=[],columns=[],column_types=[],rows=rows,row_count=len(rows),truncated=False,elapsed_ms=1,dataset_id='synthetic-v1',result_hash='a'*64)


def test_comparison_keeps_previous_value_when_current_month_is_empty():
    from enterprise_query.facts import build_answer
    period = {'start':'2018-08-01','end':'2018-09-01'}
    p = QueryPlan(metric_ids=['gmv','delivered_order_count'],time_range=period,comparison='previous_period')
    none = {'gmv':None,'delivered_order_count':0,'population_count':0}
    july = {'gmv':Decimal('242'),'delivered_order_count':3,'population_count':3}
    a = build_answer(p,[result('q1',[none]),result('q2',[july])])
    assert a.status == 'empty' and '前期有資料' in a.message
    row = a.table[0]
    assert row['gmv_previous'] == Decimal('242') and row['delivered_order_count_previous'] == 3
    for metric in p.metric_ids:
        assert row[metric] is row[metric+'_change'] is row[metric+'_growth'] is None
    assert [f.value for f in a.facts if f.metric_id == 'gmv_previous'] == [Decimal('242')]
    # Grouped queries return no current rows at all; missing must not become zero.
    p = QueryPlan(metric_ids=['gmv'],dimensions=['category'],time_range=period,comparison='previous_period',sort='value_desc',top_k=1)
    rows = [{'category':'a','gmv':Decimal('88'),'population_count':1},{'category':'b','gmv':Decimal('154'),'population_count':2}]
    a = build_answer(p,[result('q1',[]),result('q2',rows)])
    assert a.status == 'empty'
    assert a.table == [{'category':'b','gmv':None,'gmv_previous':Decimal('154'),'gmv_change':None,'gmv_growth':None}]
    # Both periods empty: unchanged. Previous empty: still answered.
    p = QueryPlan(metric_ids=['gmv'],time_range=period,comparison='previous_period')
    a = build_answer(p,[result('q1',[none]),result('q2',[none])])
    assert a.status == 'empty' and a.table == [] and a.facts == []
    assert build_answer(p,[result('q1',[july]),result('q2',[none])]).status == 'answered'
