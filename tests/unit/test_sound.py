import time
from array import array

from nodes.audio import RATE, Mixer, NullOutput
from nodes.light import NullLight
from nodes.sound import Sound
from tests.unit.test_audio import Samples


def tone() -> Samples:
    return Samples(array("h", [4000] * RATE))


def test_commands_wait_for_the_sound_thread() -> None:
    mixer = Mixer(NullOutput())
    sound = Sound(mixer, NullLight())
    sound.play(tone())
    sound.volume(40)
    assert mixer.speaking is False
    sound.step(20)
    assert mixer.speaking is True
    assert mixer.volume == 40


def test_the_light_takes_only_its_latest_state_and_goes_first() -> None:
    shown: list[str] = []

    class Recording(NullLight):
        def show(self, state: str) -> None:
            shown.append(state)

    class Slow(NullOutput):
        def write(self, block: bytes) -> None:
            assert shown[-1] == "off"

    sound = Sound(Mixer(Slow()), Recording())
    sound.play(tone())
    sound.show("playing")
    sound.show("playing")
    sound.show("off")
    sound.step(20)
    assert shown == ["off"]


def test_a_stop_fades_the_whisper_on_the_next_block() -> None:
    mixer = Mixer(NullOutput())
    sound = Sound(mixer, NullLight())
    sound.play(tone())
    sound.step(20)
    sound.stop(100)
    sound.step(40)
    assert 0 < mixer.fade_left_ms < 100


def test_the_thread_pumps_audio_until_closed() -> None:
    output = NullOutput()
    sound = Sound(Mixer(output), NullLight())
    sound.play(tone())
    sound.start()
    deadline = time.monotonic() + 2
    while output.blocks < 3 and time.monotonic() < deadline:
        time.sleep(0.01)
    sound.close()
    assert output.blocks >= 3
    assert sound.thread is not None and not sound.thread.is_alive()
