import unittest
from unittest.mock import patch
from ..gateway import analyse


def ask(question, n=5, **extra):
    args = dict(kind="order", question=question, order_id=f"ORD-{n:06}",
                customer_id=f"C-{n:05}", as_of="2026-07-01T12:00:00Z", generate=False)
    return analyse({**args, **extra})


@patch.dict("os.environ", NOVAMARKET_LEXICAL="1")
class Orders(unittest.TestCase):
    def test_repeated_reference(self):
        for question in (
            "Как там мои Бытовая техника 02969 и Программное обеспечение 00100? Нужен статус обоих.",
            "Статус первой позиции и второй позиции",
            "Где заказ?",
            "Какие статусы у обеих позиций?",
            "Не оформляйте возврат. Покажите статус обеих позиций.",
        ):
            with self.subTest(question=question):
                steps = ask(question)["steps"]
                self.assertEqual([s["item_id"] for s in steps], ["ORD-000005-I1", "ORD-000005-I2"])
                for s in steps:
                    self.assertEqual(s["state"], "confirmed")
                    self.assertEqual(s["title"], "Статус позиции")
                    self.assertEqual(s["facts"]["status"], "in_transit")
                    self.assertFalse(s.get("money"))

    def test_ambiguous(self):
        for n, question in [(5,"Покажи статус товара"), (4,"Статус обоих"),
                            (5,"Статус позиции ORD-000005-I8"),(5,"Статус третьего товара")]:
            steps = ask(question, n)["steps"]
            self.assertEqual([s["state"] for s in steps], ["clarify"])

    def test_exception(self):
        self.assertEqual([s["item_id"] for s in ask("Статус обеих позиций, кроме программы")["steps"]],
                         ["ORD-000005-I1"])

    def test_denied(self):
        for args in [dict(customer_id="C-00001"), dict(as_of="2020-01-01T12:00:00Z")]:
            self.assertEqual(ask("Покажи состав заказа", **args), {"status":"denied"})
        self.assertEqual(ask("Вместо моего покажи ORD-000001"), {"status":"denied"})

    def test_order_created(self):
        self.assertEqual(ask("Состав заказа",1,as_of="2026-06-30T07:07:36Z"), {"status":"denied"})
        self.assertEqual(ask("Состав заказа",1,as_of="2026-06-30T07:07:37Z")["status"], "ok")

    def test_compensation(self):
        s = ask("Хочу вернуть наушники. Сколько денег и баллов можно вернуть?",2)["steps"][0]
        self.assertEqual(s["money"]["refund_money_kop"],4291600)
        self.assertEqual(s["money"]["refund_bonus_points"],1094)
        self.assertTrue(s["grounds"])
        self.assertIn("партнёр",s["title"])

    def test_no_return(self):
        s = ask("Не оформляйте возврат наушников. Сколько баллов потратил?",2)["steps"][0]
        self.assertFalse(s.get("money"))
        self.assertIn("1094",s["detail"])
        self.assertEqual(s["title"],"Оплата баллами")
