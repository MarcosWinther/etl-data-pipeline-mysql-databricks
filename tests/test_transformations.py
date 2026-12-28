"""Testes unitários das transformações das camadas Silver e Gold."""

from decimal import Decimal

from src.pipeline.transformations import (
    PRICE_OUTLIER_THRESHOLD,
    build_gold,
    clean_clients,
    clean_order_items,
    clean_orders,
    clean_products,
)

AS_OF_DATE = "2026-12-28"

# Schemas espelham a Bronze: todos os campos como string,
# como lidos dos CSVs sem inferência de schema.
CLIENTES_SCHEMA = (
    "id_cliente string, nome string, email string, telefone string, "
    "cidade string, estado string, data_cadastro string"
)
PRODUTOS_SCHEMA = (
    "id_produto string, nome string, categoria string, preco string, "
    "estoque string, unidade string"
)
PEDIDOS_SCHEMA = (
    "id_pedido string, id_cliente string, data_pedido string, status string, "
    "total string, forma_pgto string"
)
ITENS_SCHEMA = (
    "id_item string, id_pedido string, id_produto string, quantidade string, "
    "preco_unit string, subtotal string"
)


def make_clients(spark, rows):
    return spark.createDataFrame(rows, CLIENTES_SCHEMA)


def make_products(spark, rows):
    return spark.createDataFrame(rows, PRODUTOS_SCHEMA)


def make_orders(spark, rows):
    return spark.createDataFrame(rows, PEDIDOS_SCHEMA)


def make_order_items(spark, rows):
    return spark.createDataFrame(rows, ITENS_SCHEMA)


class TestCleanClients:

    def test_valid_client_is_normalized_and_kept(self, spark):
        df = make_clients(spark, [
            ("1", "ana silva", "ANA@EMAIL.COM", "11988887777", "São Paulo", "sp", "2023-01-10"),
        ])

        result = clean_clients(df, AS_OF_DATE)

        assert result.count() == 1
        row = result.first()
        assert row["nome"] == "Ana Silva"
        assert row["email"] == "ana@email.com"
        assert row["estado"] == "SP"

    def test_invalid_state_is_rejected(self, spark):
        df = make_clients(spark, [
            ("1", "Juliana Paes", "ju@email.com", "2199999", "Rio", "XX", "2023-10-10"),
        ])

        assert clean_clients(df, AS_OF_DATE).count() == 0

    def test_future_registration_date_is_rejected(self, spark):
        df = make_clients(spark, [
            ("1", "Igor Errado", "igor@email.com", "99", "Manaus", "AM", "2099-01-01"),
        ])

        assert clean_clients(df, AS_OF_DATE).count() == 0

    def test_malformed_date_is_rejected_by_try_cast(self, spark):
        df = make_clients(spark, [
            ("1", "Ana Silva", "ana@email.com", "11", "São Paulo", "SP", "nao-e-data"),
        ])

        assert clean_clients(df, AS_OF_DATE).count() == 0

    def test_invalid_email_is_nulled_but_record_is_kept(self, spark):
        df = make_clients(spark, [
            ("1", "Carlos Erro", "carlos@errado", "0000", "São Paulo", "SP", "2024-12-20"),
        ])

        result = clean_clients(df, AS_OF_DATE)

        assert result.count() == 1
        assert result.first()["email"] is None

    def test_null_key_is_rejected(self, spark):
        df = make_clients(spark, [
            (None, "Sem Id", "sem@email.com", "11", "São Paulo", "SP", "2023-01-10"),
        ])

        assert clean_clients(df, AS_OF_DATE).count() == 0


class TestCleanProducts:

    def test_negative_price_is_rejected(self, spark):
        df = make_products(spark, [
            ("1", "Produto Negativo", "Teste", "-10.00", "10", "UN"),
        ])

        assert clean_products(df).count() == 0

    def test_null_category_is_rejected(self, spark):
        df = make_products(spark, [
            ("1", "Item S/ Categoria", None, "1.99", "100", "UN"),
        ])

        assert clean_products(df).count() == 0

    def test_price_outlier_is_flagged_not_discarded(self, spark):
        df = make_products(spark, [
            ("1", "Caderno", "Papelaria", "25.90", "100", "UN"),
            ("2", "Item Outlier", "Escolar", "9999.99", "1", "UN"),
        ])

        result = clean_products(df).orderBy("id_produto").collect()

        assert len(result) == 2
        assert result[0]["indicador_preco_outlier"] is False
        assert result[1]["indicador_preco_outlier"] is True

    def test_outlier_threshold_is_documented_constant(self):
        assert PRICE_OUTLIER_THRESHOLD == Decimal("1000.00")


class TestCleanOrders:

    def test_invalid_status_is_rejected(self, spark):
        clients = make_clients(spark, [
            ("1", "Ana Silva", "ana@email.com", "11", "São Paulo", "SP", "2023-01-10"),
        ])
        valid_clients = clean_clients(clients, AS_OF_DATE)

        orders = make_orders(spark, [
            ("1", "1", "2023-01-20", "Concluído", "50.00", "Pix"),
            ("2", "1", "2023-01-21", "Erro", "10.00", "Desconhecido"),
        ])

        result = clean_orders(orders, valid_clients, AS_OF_DATE)

        assert result.count() == 1
        assert result.first()["id_pedido"] == 1

    def test_negative_total_is_rejected(self, spark):
        clients = make_clients(spark, [
            ("1", "Ana Silva", "ana@email.com", "11", "São Paulo", "SP", "2023-01-10"),
        ])
        valid_clients = clean_clients(clients, AS_OF_DATE)

        orders = make_orders(spark, [
            ("1", "1", "2023-06-06", "Concluído", "-50.00", "Pix"),
        ])

        assert clean_orders(orders, valid_clients, AS_OF_DATE).count() == 0

    def test_order_without_valid_client_is_excluded(self, spark):
        clients = make_clients(spark, [
            ("1", "Ana Silva", "ana@email.com", "11", "São Paulo", "SP", "2023-01-10"),
        ])
        valid_clients = clean_clients(clients, AS_OF_DATE)

        orders = make_orders(spark, [
            ("1", "999", "2023-01-01", "Concluído", "10.00", "Pix"),
        ])

        assert clean_orders(orders, valid_clients, AS_OF_DATE).count() == 0


class TestCleanOrderItems:

    @staticmethod
    def _silver_context(spark):
        clients = clean_clients(make_clients(spark, [
            ("1", "Ana Silva", "ana@email.com", "11", "São Paulo", "SP", "2023-01-10"),
        ]), AS_OF_DATE)
        products = clean_products(make_products(spark, [
            ("1", "Caderno", "Papelaria", "10.00", "100", "UN"),
        ]))
        orders = clean_orders(make_orders(spark, [
            ("1", "1", "2023-01-20", "Concluído", "50.00", "Pix"),
        ]), clients, AS_OF_DATE)
        return orders, products

    def test_subtotal_is_recalculated_and_divergence_flagged(self, spark):
        valid_orders, valid_products = self._silver_context(spark)

        items = make_order_items(spark, [
            ("1", "1", "1", "3", "10.00", "35.00"),
        ])

        result = clean_order_items(items, valid_orders, valid_products)

        row = result.first()
        assert row["subtotal"] == Decimal("30.00")
        assert row["subtotal_divergente"] is True

    def test_consistent_subtotal_is_not_flagged(self, spark):
        valid_orders, valid_products = self._silver_context(spark)

        items = make_order_items(spark, [
            ("1", "1", "1", "3", "10.00", "30.00"),
        ])

        row = clean_order_items(items, valid_orders, valid_products).first()

        assert row["subtotal"] == Decimal("30.00")
        assert row["subtotal_divergente"] is False

    def test_nonpositive_quantity_is_rejected(self, spark):
        valid_orders, valid_products = self._silver_context(spark)

        items = make_order_items(spark, [
            ("1", "1", "1", "0", "10.00", "0.00"),
        ])

        assert clean_order_items(items, valid_orders, valid_products).count() == 0

    def test_item_without_valid_product_is_excluded(self, spark):
        valid_orders, _ = self._silver_context(spark)
        valid_products = clean_products(
            spark.createDataFrame([], PRODUTOS_SCHEMA)
        )

        items = make_order_items(spark, [
            ("1", "1", "999", "1", "10.00", "10.00"),
        ])

        assert clean_order_items(items, valid_orders, valid_products).count() == 0


class TestBuildGold:

    @staticmethod
    def _build_silver(spark):
        clients = clean_clients(make_clients(spark, [
            ("1", "ana silva", "ana@email.com", "11", "São Paulo", "SP", "2023-01-10"),
        ]), AS_OF_DATE)
        products = clean_products(make_products(spark, [
            ("1", "Caderno", "Papelaria", "25.00", "100", "UN"),
        ]))
        orders = clean_orders(make_orders(spark, [
            ("1", "1", "2023-01-20", "Concluído", "50.00", "Pix"),
            ("2", "1", "2023-02-20", "Cancelado", "25.00", "Pix"),
        ]), clients, AS_OF_DATE)
        items = clean_order_items(make_order_items(spark, [
            ("1", "1", "1", "2", "25.00", "50.00"),
            ("2", "2", "1", "1", "25.00", "25.00"),
        ]), orders, products)
        return clients, products, orders, items

    def test_canceled_orders_are_excluded_from_fact(self, spark):
        clients, products, orders, items = self._build_silver(spark)

        result = build_gold(orders, clients, items, products)

        assert result.count() == 1
        row = result.first()
        assert row["id_pedido"] == 1
        assert row["faturamento"] == Decimal("50.00")

    def test_fact_has_expected_columns(self, spark):
        clients, products, orders, items = self._build_silver(spark)

        columns = set(build_gold(orders, clients, items, products).columns)

        assert columns == {
            "id_pedido", "id_item", "data_pedido", "id_cliente", "cliente",
            "estado", "id_produto", "produto", "categoria", "quantidade",
            "preco_unit", "faturamento", "subtotal_divergente",
        }
