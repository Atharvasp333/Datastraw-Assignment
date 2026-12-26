import asyncio
from types import SimpleNamespace

from livekit.agents.llm import ChatMessage

from aura_agent import main
from aura_agent.prompt import CHECK_IN_INSTRUCTIONS, GOODBYE_INSTRUCTIONS


class FakeSession:
    """Just enough of AgentSession to drive handle_silence without any network."""

    def __init__(self):
        self.handlers = {}
        self.said = []
        self.shut_down = False

    def on(self, event):
        def register(fn):
            self.handlers.setdefault(event, []).append(fn)
            return fn

        return register

    def emit(self, event, payload):
        for fn in self.handlers.get(event, []):
            fn(payload)

    async def generate_reply(self, instructions):
        self.said.append(instructions)

    def shutdown(self):
        self.shut_down = True


def user_state(new_state):
    return SimpleNamespace(new_state=new_state)


def user_message():
    return SimpleNamespace(item=ChatMessage(role="user", content=["hello"]))


def run(scenario, monkeypatch):
    monkeypatch.setattr(main, "CHECK_IN_WAIT_S", 0.05)

    async def wrapper():
        session = FakeSession()
        main.handle_silence(session)
        await scenario(session)
        return session

    return asyncio.run(wrapper())


def test_silence_checks_in_once_then_says_goodbye_and_ends(monkeypatch):
    async def scenario(session):
        session.emit("user_state_changed", user_state("away"))
        await asyncio.sleep(0.3)

    session = run(scenario, monkeypatch)
    assert session.said == [CHECK_IN_INSTRUCTIONS, GOODBYE_INSTRUCTIONS]
    assert session.shut_down


def test_caller_speaking_after_check_in_cancels_goodbye(monkeypatch):
    async def scenario(session):
        session.emit("user_state_changed", user_state("away"))
        await asyncio.sleep(0.02)  # check-in done, still waiting
        session.emit("user_state_changed", user_state("speaking"))
        await asyncio.sleep(0.2)

    session = run(scenario, monkeypatch)
    assert session.said == [CHECK_IN_INSTRUCTIONS]
    assert not session.shut_down


def test_a_real_reply_resets_the_check_in(monkeypatch):
    async def scenario(session):
        session.emit("user_state_changed", user_state("away"))
        await asyncio.sleep(0.02)
        session.emit("user_state_changed", user_state("speaking"))
        session.emit("conversation_item_added", user_message())
        session.emit("user_state_changed", user_state("away"))
        await asyncio.sleep(0.02)
        session.emit("user_state_changed", user_state("speaking"))
        await asyncio.sleep(0.1)

    session = run(scenario, monkeypatch)
    assert session.said == [CHECK_IN_INSTRUCTIONS, CHECK_IN_INSTRUCTIONS]
    assert not session.shut_down


def test_noise_without_a_reply_does_not_earn_a_second_check_in(monkeypatch):
    async def scenario(session):
        session.emit("user_state_changed", user_state("away"))
        await asyncio.sleep(0.02)
        session.emit("user_state_changed", user_state("speaking"))  # a cough, no transcript
        session.emit("user_state_changed", user_state("away"))
        await asyncio.sleep(0.2)

    session = run(scenario, monkeypatch)
    assert session.said == [CHECK_IN_INSTRUCTIONS, GOODBYE_INSTRUCTIONS]
    assert session.shut_down
