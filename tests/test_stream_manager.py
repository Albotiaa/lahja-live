import copy

import numpy as np

from lahja import config as C
from lahja.engine.stream_manager import StreamSession
from tests.fakes import FakeBackend, FakeVAD, silence, tone

SR = 16000


def make(**over):
    cfg = copy.deepcopy(C.load())
    cfg["streaming"].update({"interval_s": 0.0, "min_audio_s": 0.3, **over})
    return StreamSession("s1", cfg, FakeVAD()), FakeBackend()


def feed(sess, audio):
    for i in range(0, len(audio), 1600):
        sess.push(audio[i:i + 1600])


def run_jobs(sess, backend, now=1e9):
    updates = []
    while (job := sess.next_job(now)) is not None:
        res = backend.decode(job.audio)
        updates.append(sess.apply(job, res.words, res.seconds))
        now += 1
    return updates


def test_speech_creates_partial_jobs_and_pause_flushes_everything():
    sess, be = make()
    feed(sess, silence(0.5))
    assert sess.next_job(1e9) is None          # nothing to decode in silence
    feed(sess, tone(2.0))
    ups = run_jobs(sess, be)
    assert ups and ups[0].kind == "partial"
    feed(sess, silence(1.0))                   # pause closes the utterance
    ups = run_jobs(sess, be)
    assert ups[-1].kind == "final"
    committed = [w.text for w in sess.policy.committed]
    assert committed == ["w0", "w1", "w2", "w3"]
    assert ups[-1].drafts == []


def test_word_times_are_in_stream_time():
    sess, be = make()
    feed(sess, silence(1.0))
    feed(sess, tone(1.0))
    feed(sess, silence(1.0))
    run_jobs(sess, be)
    first = sess.policy.committed[0]
    assert 0.9 <= first.start <= 1.1           # speech started at 1.0 s


def test_interval_limits_partial_passes():
    sess, be = make(interval_s=0.5)
    feed(sess, tone(1.0))
    assert sess.next_job(100.0) is not None
    feed(sess, tone(0.1))
    assert sess.next_job(100.2) is None        # too soon
    assert sess.next_job(100.6) is not None


def test_buffer_is_trimmed_to_last_committed_word():
    sess, be = make(max_buffer_s=3.0)
    feed(sess, tone(2.0))
    run_jobs(sess, be)
    feed(sess, tone(2.0))
    run_jobs(sess, be)
    feed(sess, tone(0.2))
    run_jobs(sess, be)
    assert len(sess.buf) / SR <= 3.0 + 0.5
    assert sess.buf_start > 0


def test_clear_is_signalled_once_after_silence():
    sess, be = make()
    feed(sess, tone(1.0))
    feed(sess, silence(1.0))
    run_jobs(sess, be)
    feed(sess, silence(1.0))
    assert not sess.should_clear()             # 2 s of silence < 3 s
    feed(sess, silence(1.5))
    assert sess.should_clear()
    assert not sess.should_clear()


def test_draft_holdback_hides_words_at_the_buffer_end():
    sess, be = make(draft_holdback_s=0.6)
    feed(sess, tone(2.0))
    job = sess.next_job(1e9)
    res = be.decode(job.audio)
    upd = sess.apply(job, res.words, 0.0)
    assert upd.drafts and all(w.end <= job.end_s - 0.6 for w in upd.drafts)


def test_end_of_stream_closes_open_utterance():
    sess, be = make()
    feed(sess, tone(1.0))
    sess.end_of_stream()
    ups = run_jobs(sess, be)
    assert ups[-1].kind == "final"
    assert [w.text for w in sess.policy.committed] == ["w0", "w1"]


def test_too_short_final_is_not_decoded_and_commits_drafts():
    sess, be = make(min_audio_s=0.3)
    feed(sess, tone(1.0))
    run_jobs(sess, be)                  # one partial: drafts w0 w1
    sess._queue_final(tone(0.1), sess.buf_start)
    job = sess.next_job(1e9)
    assert job.kind == "final" and len(job.audio) == 0
    upd = sess.apply(job, [], 0.0)
    assert [w.text for w in upd.commit] == ["w0", "w1"]


def test_unknown_config_override_is_an_error():
    import pytest
    with pytest.raises(KeyError):
        C.load(sets=["streaming.intervall_s=0.3"])


def test_stable_drafts_need_two_passes_and_drafts_can_be_turned_off():
    sess, be = make(draft_min_passes=2)
    feed(sess, tone(1.0))
    ups = run_jobs(sess, be)
    assert ups[0].drafts == []                     # first pass: nothing seen twice yet
    feed(sess, tone(0.5))
    ups = run_jobs(sess, be)
    assert [w.text for w in ups[-1].drafts] == ["w2"] or ups[-1].commit
    sess2, be2 = make(show_drafts=False)
    feed(sess2, tone(1.5))
    assert all(u.drafts == [] for u in run_jobs(sess2, be2))
