"""Only generalize across editions when all underlying actions support the statement."""
import re

from .language import norm

SHARED={
    "BONUS-CAP-REDISTRIBUTE":("перераспределить остаток","Когда одна позиция достигла лимита, распределите остаток между позициями со свободным лимитом."),
    "BONUS-NO-OVER-LIMIT":("пересчитать оплату","Сверх общего лимита баллы не списывают. Ограничьте списание и пересчитайте сумму к оплате."),
    "CANCEL-AFTER-DELIVERY":("отмену не оформлять","После получения отмена недоступна. Перейдите к процедуре возврата."),
    "CLAIM-MISSING-EVIDENCE":("только недостающие","Запросите только недостающие материалы претензии. Повторно собирать весь комплект не нужно."),
    "DELIVERY-SELLER":("направить запрос партнеру","Направьте запрос о движении отправления продавцу-партнёру и проконтролируйте ответ."),
    "ID-AMBIGUOUS":("модели или артикула","Уточните модель или артикул товара, чтобы отличить нужную позицию."),
    "ID-FOREIGN":("не раскрывать сведения","Данные чужого заказа раскрывать нельзя. Сообщите только общую причину отказа."),
    "ID-UNVERIFIED":("подтверждение личности","Сначала подтвердите личность покупателя в канале обращения. До проверки не раскрывайте сведения о заказе."),
    "PROMO-ELIGIBLE":("участвующим позициям","Скидку применяют только к участвующим позициям. Сохраните распределение скидки по товарам."),
    "RETURN-MISSING-FACTS":("без подтверждения суммы","До уточнения недостающих данных о товаре сумму возврата подтверждать нельзя."),
    "PAY-HOLD":("зарезервированы","Резерв означает временную блокировку средств. Это ещё не подтверждение окончательного списания."),
    "PAY-REFUND-EXPECTED-VS-DONE":("различать ожидаемый","Ожидаемая выплата ещё не подтверждает зачисление. Сначала проверьте факт исполнения."),
    "PAY-DUPLICATE-NOTIFICATION":("одной операцией","Повторное уведомление с тем же ID относится к одной операции. Не удваивайте сумму списания."),
}


def summary(key,entries):
    regular=[e for e in entries if not e.get("conflict_group")]
    actions={e["action"] for e in regular}
    if key=="WARRANTY-OWN" and regular and all("сервисном центре NovaMarket" in a for a in actions):
        return "Для собственных аксессуаров после диагностики предусмотрен сервисный центр NovaMarket. Для другой категории нужно проверить отдельные условия."
    if not actions:
        return overview(key,entries)
    if key in SHARED:
        evidence,text=SHARED[key]
        if all(evidence in norm(a) for a in actions):
            return text
    if len(actions)==1 and key in ("BONUS-PROPORTIONAL","RETURN-STANDARD","WARRANTY-PARTNER","RETURN-PARTNER-POLICY"):
        return re.sub(r";\s*([а-яё])",lambda m:". "+m[1].upper(),next(iter(actions))).rstrip(".")+"."
    result=overview(key,entries)
    if result.startswith("Действие зависит"):
        return "Какой вариант условия относится к обращению? В доступных пунктах различаются действия."
    return re.sub(r";\s*([а-яё])",lambda m:". "+m[1].upper(),result).replace(";",".")


def overview(key,entries):
    """Only present a shared conclusion if every cited non-conflicting variant supports it."""
    regular=[e for e in entries if not e.get("conflict_group")]
    if not regular:
        return "Условия противоречат друг другу. Решение требует проверки специалистом."
    actions={e["action"] for e in regular}
    if key=="RETURN-STANDARD":
        windows=sorted({int(m[1]) for a in actions if (m:=re.search(r"окно возврата (\d+) календарн",a))})
        if windows:
            return ("Единого срока нет. В найденных правилах встречаются окна возврата "
                    +", ".join(map(str,windows))+" кал. дн. Уточните категорию, продавца и дату получения.")
    if key=="PROMO-BONUS-INCOMPATIBLE" and all("либо скидка, либо бонусы" in a for a in actions):
        return "Если акция запрещает совмещение, предложите клиенту выбрать скидку или списание баллов."
    if key=="CLAIM-OPEN-REPEAT" and all("не создавать дубль" in a for a in actions):
        return "Повторная претензия не нужна. Продолжите работу по открытому обращению."
    if key=="CANCEL-AFTER-HANDOVER" and all("остановку отправления" in a for a in actions):
        return "Запросите остановку у перевозчика. До подтверждения не обещайте отмену. При отказе рассмотрите возврат."
    if key=="PAY-DOUBLE-CHARGE" and all("обе операции" in a for a in actions):
        return "Если подтверждены два списания, передайте обе операции платёжной группе для проверки дубля."
    if len(actions)==1:
        return next(iter(actions))
    common={v.split(";")[0] for v in actions}
    if len(common)==1:
        return next(iter(common))+"."
    return "Действие зависит от условий. Выберите подходящий пункт и проверьте исключения."
