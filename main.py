"""
Веб-приложение для решения транспортной задачи методом северо-западного угла.

Интерфейс работает в браузере:
- пользователь задает размер таблицы;
- заполняет матрицу тарифов кликами по ячейкам;
- вводит запасы и потребности;
- получает план перевозок и итоговую стоимость.
"""

from __future__ import annotations

from typing import List, Tuple

from flask import Flask, render_template, request


Matrix = List[List[float]]
Vector = List[float]

app = Flask(__name__)


def build_default_costs(rows: int, cols: int) -> Matrix:
    """
    Создает матрицу тарифов по умолчанию для указанного размера.

    Ячейки заполняются нулями, чтобы пользователь сразу видел таблицу
    и мог вводить значения вручную.
    """
    return [[0.0 for _ in range(cols)] for _ in range(rows)]


def parse_number(value: str, field_name: str) -> float:
    """
    Преобразует строку из формы в число float.

    Если пользователь оставил поле пустым или ввел не число,
    генерируется ValueError с понятным текстом ошибки.
    """
    clean = value.strip().replace(",", ".")
    if clean == "":
        raise ValueError(f"Поле '{field_name}' пустое.")
    try:
        return float(clean)
    except ValueError as error:
        raise ValueError(f"Поле '{field_name}' должно быть числом.") from error


def parse_form_matrix(form_data: dict, rows: int, cols: int) -> Matrix:
    """
    Считывает матрицу тарифов из HTML-формы.

    Имена полей формируются как c_<row>_<col>, например c_0_1.
    На выходе возвращается матрица размером rows x cols.
    """
    matrix: Matrix = []
    for i in range(rows):
        row: List[float] = []
        for j in range(cols):
            field = f"c_{i}_{j}"
            row.append(parse_number(form_data.get(field, ""), f"Тариф [{i + 1},{j + 1}]"))
        matrix.append(row)
    return matrix


def parse_form_vector(form_data: dict, prefix: str, count: int, label: str) -> Vector:
    """
    Считывает вектор из HTML-формы.

    Для запаса используются поля s_<i>, для потребностей d_<j>.
    Возвращается список чисел длины count.
    """
    values: Vector = []
    for idx in range(count):
        field = f"{prefix}_{idx}"
        values.append(parse_number(form_data.get(field, ""), f"{label} {idx + 1}"))
    return values


def balance_transport_problem(costs: Matrix, supply: Vector, demand: Vector) -> Tuple[Matrix, Vector, Vector]:
    """
    Балансирует задачу, если сумма запасов не равна сумме потребностей.

    - Если запасов больше, добавляется фиктивный потребитель (столбец) с нулевыми тарифами.
    - Если потребностей больше, добавляется фиктивный поставщик (строка) с нулевыми тарифами.
    """
    total_supply = sum(supply)
    total_demand = sum(demand)

    balanced_costs = [row[:] for row in costs]
    balanced_supply = supply[:]
    balanced_demand = demand[:]

    if total_supply > total_demand:
        diff = total_supply - total_demand
        for row in balanced_costs:
            row.append(0.0)
        balanced_demand.append(diff)
    elif total_demand > total_supply:
        diff = total_demand - total_supply
        balanced_costs.append([0.0 for _ in range(len(demand))])
        balanced_supply.append(diff)

    return balanced_costs, balanced_supply, balanced_demand


def northwest_corner_method(costs: Matrix, supply: Vector, demand: Vector) -> Matrix:
    """
    Строит опорный план методом северо-западного угла.

    Алгоритм:
    1) Начинаем в верхнем левом углу.
    2) В текущую клетку ставим min(остаток запаса, остаток потребности).
    3) Переходим вниз или вправо в зависимости от того, что закончилось.
    4) Повторяем, пока не обработаем все строки и столбцы.
    """
    rows = len(costs)
    cols = len(costs[0])
    plan = [[0.0 for _ in range(cols)] for _ in range(rows)]

    remaining_supply = supply[:]
    remaining_demand = demand[:]

    i, j = 0, 0
    while i < rows and j < cols:
        amount = min(remaining_supply[i], remaining_demand[j])
        plan[i][j] = amount
        remaining_supply[i] -= amount
        remaining_demand[j] -= amount

        if abs(remaining_supply[i]) < 1e-12 and abs(remaining_demand[j]) < 1e-12:
            i += 1
            j += 1
        elif abs(remaining_supply[i]) < 1e-12:
            i += 1
        elif abs(remaining_demand[j]) < 1e-12:
            j += 1

    return plan


def total_cost(costs: Matrix, plan: Matrix) -> float:
    """
    Считает суммарную стоимость перевозок:
    сумма(cost[i][j] * plan[i][j]) по всем i и j.
    """
    result = 0.0
    for i in range(len(costs)):
        for j in range(len(costs[0])):
            result += costs[i][j] * plan[i][j]
    return result


def matrix_as_strings(matrix: Matrix) -> List[List[str]]:
    """
    Готовит матрицу к отображению в HTML, форматируя числа до 2 знаков.
    """
    return [[f"{value:.2f}" for value in row] for row in matrix]


@app.get("/")
def index() -> str:
    """
    Показывает главную страницу с таблицей по умолчанию.
    """
    rows = 3
    cols = 3
    costs = [
        [2.0, 3.0, 1.0],
        [5.0, 4.0, 8.0],
        [5.0, 6.0, 8.0],
    ]
    supply = [180.0, 80.0, 120.0]
    demand = [100.0, 120.0, 160.0]
    return render_template(
        "index.html",
        rows=rows,
        cols=cols,
        costs=costs,
        supply=supply,
        demand=demand,
        plan=None,
        balanced_costs=None,
        final_cost=None,
        status_message="Заполните таблицу и нажмите 'Решить'.",
        error_message=None,
    )


@app.post("/resize")
def resize_table() -> str:
    """
    Меняет размер матрицы в интерфейсе и рисует новую пустую таблицу.

    Этот маршрут делает заполнение удобнее: можно быстро создать
    таблицу нужного размера без ручной правки текста.
    """
    try:
        rows = int(parse_number(request.form.get("rows", ""), "Количество поставщиков"))
        cols = int(parse_number(request.form.get("cols", ""), "Количество потребителей"))
        if rows <= 0 or cols <= 0:
            raise ValueError("Размеры таблицы должны быть больше нуля.")
        if rows > 20 or cols > 20:
            raise ValueError("Для удобства ограничение: не более 20x20.")

        costs = build_default_costs(rows, cols)
        supply = [0.0 for _ in range(rows)]
        demand = [0.0 for _ in range(cols)]
        return render_template(
            "index.html",
            rows=rows,
            cols=cols,
            costs=costs,
            supply=supply,
            demand=demand,
            plan=None,
            balanced_costs=None,
            final_cost=None,
            status_message="Новая таблица создана. Заполните значения и нажмите 'Решить'.",
            error_message=None,
        )
    except ValueError as error:
        return render_template(
            "index.html",
            rows=3,
            cols=3,
            costs=build_default_costs(3, 3),
            supply=[0.0, 0.0, 0.0],
            demand=[0.0, 0.0, 0.0],
            plan=None,
            balanced_costs=None,
            final_cost=None,
            status_message="",
            error_message=str(error),
        )


@app.post("/solve")
def solve() -> str:
    """
    Обрабатывает нажатие кнопки 'Решить':
    - читает данные из формы;
    - балансирует задачу;
    - строит план методом северо-западного угла;
    - считает итоговую стоимость;
    - отдает результат на страницу.
    """
    rows = int(request.form.get("rows", 0))
    cols = int(request.form.get("cols", 0))

    try:
        if rows <= 0 or cols <= 0:
            raise ValueError("Некорректные размеры таблицы.")

        costs = parse_form_matrix(request.form, rows, cols)
        supply = parse_form_vector(request.form, "s", rows, "Запас")
        demand = parse_form_vector(request.form, "d", cols, "Потребность")

        balanced_costs, balanced_supply, balanced_demand = balance_transport_problem(costs, supply, demand)
        plan = northwest_corner_method(balanced_costs, balanced_supply, balanced_demand)
        final_cost = total_cost(balanced_costs, plan)
        balanced_note = "Задача сбалансирована."
        if len(balanced_costs) != rows or len(balanced_costs[0]) != cols:
            balanced_note = "Задача была несбалансированной: добавлен фиктивный поставщик/потребитель."

        return render_template(
            "index.html",
            rows=rows,
            cols=cols,
            costs=costs,
            supply=supply,
            demand=demand,
            plan=matrix_as_strings(plan),
            balanced_costs=matrix_as_strings(balanced_costs),
            final_cost=f"{final_cost:.2f}",
            status_message=balanced_note,
            error_message=None,
        )
    except ValueError as error:
        return render_template(
            "index.html",
            rows=rows if rows > 0 else 3,
            cols=cols if cols > 0 else 3,
            costs=build_default_costs(rows if rows > 0 else 3, cols if cols > 0 else 3),
            supply=[0.0 for _ in range(rows if rows > 0 else 3)],
            demand=[0.0 for _ in range(cols if cols > 0 else 3)],
            plan=None,
            balanced_costs=None,
            final_cost=None,
            status_message="",
            error_message=str(error),
        )


def main() -> None:
    """
    Точка входа. Запускает локальный веб-сервер Flask.

    После старта откройте в браузере:
    http://127.0.0.1:5000
    """
    app.run(host="127.0.0.1", port=5000, debug=False)


if __name__ == "__main__":
    main()
