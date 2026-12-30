import unittest
from unittest.mock import patch
from ..client import LabError
from ..gateway import analyse
from ..spelling import query
from ..snapshot import verify


def guide(q, **extra):
    return analyse(dict(kind="guide", question=q, as_of="2026-07-01T12:00:00Z",
                        generate=False, **extra))


@patch.dict("os.environ", NOVAMARKET_LEXICAL="1")
class Search(unittest.TestCase):
    def test_spell(self):
        self.assertEqual(query("отмнеить заказ"),"отменить заказ")
        self.assertEqual(query("ПРМОКОД и бонсы"),"промокод и бонусы")
        self.assertEqual(query("Не отменять ORD-000009-I2, 14.05.2025"),
                         "не отменять ord-000009-i2, 14.05.2025")
        self.assertEqual(query("Без возврата 5500"),"без возврата 5500")

    def test_multi(self):
        r=guide("Как отменить заказ у перевозчика? Что делать, если деньги списали дважды?")
        self.assertEqual([s["key"] for s in r["steps"]], ["CANCEL-AFTER-HANDOVER","PAY-DOUBLE-CHARGE"])
        self.assertEqual(r["search_mode"],"lexical")
        for s in r["steps"]:
            for g in s["grounds"]:
                self.assertEqual(g["quote"],"\n".join(g["lines"][g["start_line"]-1:g["end_line"]]).strip())
                self.assertLessEqual(g["published_at"],"2026-07-01")

    def test_gaps(self):
        for text,key in [("Как отменить заказ?", "handover"), ("Хочу вернуть товар","reason"),
                         ("Какие у вас условия гарантии?", "seller_type")]:
            r=guide(text)
            self.assertEqual((r["outcome"],r["missing"]),("clarify",[key]))
            self.assertFalse(r["steps"])
            self.assertIn("?",r["message"])

    def test_payment_channel(self):
        for term,expected in [("на карте","card"),("через СБП","sbp"),("в кошельке","wallet")]:
            step=guide(f"Деньги заморожены {term}. Их списали?")["steps"][0]
            self.assertEqual(step["key"],"PAY-HOLD")
            self.assertEqual({g["condition"].split()[1] for g in step["grounds"]},{expected})
        self.assertGreater(len(guide("Деньги заморожены")["steps"][0]["grounds"]),6)

    def test_ownership(self):
        self.assertEqual(guide("Где мой заказ?"),{"status":"order_required"})
        self.assertEqual(guide("Покажи ORD-000001"),{"status":"order_required"})

    def test_aggregates(self):
        self.assertEqual(guide("Сколько заказов в базе NovaMarket?")["total"],50000)
        for text in ("Сколько заказов отменили вчера?", "Какие сейчас вакансии?", "Бесплатная доставка есть?"):
            r=guide(text)
            self.assertEqual(r["outcome"],"unsupported")
            self.assertNotIn("total",r)

    def test_missing_models(self):
        with patch("novamarket_mvp.client.Ollama.tags",side_effect=LabError("offline")):
            r=guide("Сколько дней есть на возврат исправного товара?")
        self.assertEqual(r["steps"][0]["key"],"RETURN-STANDARD")
        self.assertEqual(r["search_mode"],"lexical")

    def test_data_integrity(self):
        info=verify(documents=True)[2]
        self.assertEqual((len(info["docs"]),info["count"]),(1000,5000))
        with patch("novamarket_mvp.snapshot.INFO",dict(info,files={"catalog.json":"0"*64})):
            self.assertEqual(guide("Как вернуть товар?"),{"status":"error","code":"verification"})

    def test_profile(self):
        self.assertEqual(guide("Другой профиль",profile="demo"),{"status":"invalid"})
