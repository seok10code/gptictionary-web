import unittest
from unittest.mock import patch
from backend.app.services import note_question_intent as intent, note_pair_editor as editor


def turn(question, answer):
    return dict(source_id=1, question=question, answer=answer)


def prediction(word, kind):
    return intent.SingleIntent(classification=intent.LexicalIntent(
        intent=kind, words=[intent.LexicalCandidate(vocabulary=word, question_quote=word,
            requested_meaning='', requested_usage='', requested_part_of_speech='')]))


class WordRouting(unittest.TestCase):
    def test_routing_and_validation(self):
        cases = [
            ('쉐이디가 무슨뜻이야?', '**shady**는 형용사예요. He seems shady.', 'shady', 'translation'),
            ('셰이디가 무슨 뜻이야?', 'Shady는 수상한이란 뜻이에요.', 'shady', 'word'),
            ('Shady가 무슨뜻이야?', 'shady는 형용사예요.', 'shady', 'word'),
            ('네포 베이비가 무슨 뜻이야?', 'nepo baby는 명사야.', 'nepo baby', 'translation'),
            ('nepo baby 뜻이 뭐야?', '**nepo baby**는 명사야.', 'nepo baby', 'word'),
            ('run out of 뜻이 뭐야?', 'run out of는 다 쓰다.', 'run out of', 'word'),
            ('call off 뜻이 뭐야?', 'call off는 취소하다.', 'call off', 'word'),
            ('비서가 영어로 뭐애 세크터리? 이렇게 발음하던데', '비서는 secretary야.', 'secretary', 'translation'),
            ('설사가 영어로 뭐야? 다이에리아? 이러던데', '설사는 diarrhea야.', 'diarrhea', 'translation'),
        ]
        for question, answer, word, kind in cases:
            with self.subTest(question=question), patch.object(intent, 'classify_one', return_value=prediction(word, kind)):
                t = turn(question, answer)
                self.assertEqual(editor.route_pair(t, [], []).route, 'word')
                req = intent.classify_question(t)
                self.assertFalse(req.review_required, req.review_reason)
                self.assertEqual([w.vocabulary for w in req.words], [word])
                self.assertFalse(intent.invalid_request(req, t))

    def test_reject_example_or_gloss(self):
        t = turn('쉐이디가 무슨뜻이야?', 'shady는 수상한. a shady character')
        for wrong in ('character', '쉐이디', 'shady character'):
            with patch.object(intent, 'classify_one', return_value=prediction(wrong, 'translation')):
                self.assertTrue(intent.classify_question(t).review_required)

    def test_no_forced_word(self):
        for question, answer in [
            ('이 문장이 무슨 뜻이야?', 'shady는 형용사'),
            ('쉐이디가 무슨 뜻이야?', '예문을 볼게.\nshady는 형용사'),
            ('shady랑 suspicious 차이가 뭐야?', 'shady는 형용사'),
            ('Is this what you are saying? 여기서 what 문법 머야', 'what은 관계대명사'),
            ('He seems shady 뜻이 뭐야?', 'He seems shady는 수상해 보인다는 말'),
            ('run out of 뜻이 뭐야?', 'run은 달리다'),
        ]:
            t = turn(question, answer)
            self.assertFalse(intent.translation_target(t))
            self.assertNotEqual(intent.request_kind(t, intent.literal_request_target(question)), 'lexical')


if __name__ == '__main__':
    unittest.main()
