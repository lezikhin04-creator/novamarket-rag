"""A small set of database facts. No executable query originates from user input."""
import re
import sqlite3


def count_question(question, db, at):
    text=" ".join(question.casefold().strip(" .?!").split())
    match=re.fullmatch(r"(?:сколько|какое количество|покажи количество) "
        r"(?:(?:у нас|всего|в базе|в novamarket|оформлено|зарегистрировано) )*"
        r"(заказов|клиентов|покупателей|позиций в заказах)"
        r"(?: (?:всего|у нас|в базе|в системе|в компании|в магазине|novamarket|в novamarket|оформлено|зарегистрировано))*",text)
    if not match:
        return None
    entity=match[1]
    table={"заказов":"orders","клиентов":"customers","покупателей":"customers",
           "позиций в заказах":"order_items"}[entity]
    con=sqlite3.connect(db.as_uri()+"?mode=ro",uri=True)
    try:
        total=con.execute(f"SELECT COUNT(*) FROM {table} WHERE created_at<=?",(at,)).fetchone()[0]
    finally:
        con.close()
    return dict(status="ok",kind="count",entity=entity,total=total,table=table,
                context=dict(question=question,as_of=at),mode="deterministic")
