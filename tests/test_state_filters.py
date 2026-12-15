import asyncio
from types import SimpleNamespace

import pytest

from enterprise_query.compiler import compile_plan
from enterprise_query.contracts import QueryPlan
from enterprise_query.fixed_templates import bind_template
from enterprise_query.service import Service
from tests.test_service import FakeExecutor, req


def plan(value):
    return QueryPlan(time_range={'start': '2018-07-01', 'end': '2018-08-01'},
                     filters=[dict(field='state', operator='in' if isinstance(value, list) else 'eq', value=value)])


@pytest.mark.parametrize('value', ['delivered', 'ZZ', '', 'ＳＰ', "SP' OR 1=1 --",
                                   ['SP', 'delivered'], ['RJ', 'XX']])
def test_invalid_state_never_compiles(value):
    with pytest.raises(ValueError, match='state'):
        compile_plan(plan(value))


def test_state_binding_keeps_all_valid_values():
    assert compile_plan(plan(['SP', 'DF', 'RJ']))[0].parameters[2:] == ('SP', 'DF', 'RJ')


def test_fixed_template_rejects_unknown_state():
    with pytest.raises(ValueError, match='state'):
        bind_template(SimpleNamespace(state='ZZ', template_id='sales_total',
                                      period=plan('SP').time_range, comparison='none'))


def test_mock_state_correction_does_not_silently_drop_filter():
    async def run():
        service = Service(FakeExecutor)
        r = req('2018年7月ZZ州GMV')
        a = await service.ask(r)
        assert a.status == 'needs_clarification' and a.usage['sql_selects'] == 0
        r.request_id, r.revision, r.clarification = 'r2', 2, 'SP'
        b = await service.ask(r)
        assert b.status == 'answered' and b.usage['sql_selects'] == 1
        assert b.evidence[0].parameters[-1] == 'SP'
        assert not service.tasks[r.session_id].memory.get('awaiting_state')
    asyncio.run(run())


def test_bad_model_state_cannot_reach_executor_or_bypass_clarification_limit():
    class WrongState:
        mode = 'mock'

        def decide(self, request, memory):
            return dict(action='query', message='ok', plan=plan('delivered'))

    async def run():
        service = Service(lambda: pytest.fail('unexpected database access'))
        service.provider = WrongState()
        for i, status in enumerate(['needs_clarification', 'needs_clarification', 'rejected'], 1):
            r = req('2018年7月GMV')
            r.request_id, r.revision = str(i), i
            if i > 1:
                r.clarification = 'SP'
            a = await service.ask(r)
            assert a.status == status
            assert a.usage['sql_selects'] == 0
            assert a.usage['clarification_rounds'] == min(i, 2)
    asyncio.run(run())



@pytest.mark.parametrize('reply,expected', [('sp、RJ州', ['SP', 'RJ']), ('不限州別', [])])
def test_corrected_state_selection(reply, expected):
    async def run():
        service = Service(FakeExecutor)
        r = req('2018年7月ZZ州GMV')
        assert (await service.ask(r)).status == 'needs_clarification'
        r.request_id, r.revision, r.clarification = 'r2', 2, reply
        b = await service.ask(r)
        assert b.status == 'answered'
        assert b.evidence[0].parameters[2:] == expected
    asyncio.run(run())


@pytest.mark.parametrize('replacement', [[], [dict(field='state', value='RJ')]])
def test_model_cannot_ignore_state_reply(replacement):
    class DropsState:
        mode = 'mock'

        def decide(self, request, memory):
            query = plan('delivered').model_dump()
            if request.clarification:
                query['filters'] = replacement
            return dict(action='query', message='ok', plan=query)

    async def run():
        service = Service(lambda: pytest.fail('unexpected database access'))
        service.provider = DropsState()
        r = req('2018年7月GMV')
        assert (await service.ask(r)).status == 'needs_clarification'
        r.request_id, r.revision, r.clarification = 'r2', 2, 'SP'
        b = await service.ask(r)
        assert b.status == 'needs_clarification' and b.usage['sql_selects'] == 0
    asyncio.run(run())
