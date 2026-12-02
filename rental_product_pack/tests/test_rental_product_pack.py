# Part of rental-vertical See LICENSE file for full copyright and licensing details.

from dateutil.relativedelta import relativedelta

from odoo import fields
from odoo.tests import tagged

from odoo.addons.rental_base.tests.stock_common import RentalStockCommon


# The confirm-time push machinery lives in rental_routing, which is not in
# the dependency tree of rental_product_pack. Run after the full registry
# is loaded.
@tagged("post_install", "-at_install", "standard")
class TestRentalProductPack(RentalStockCommon):
    def _rental_confirm_push_active(self):
        """True if rental_routing's confirm-time push is loaded.

        The return picking at SO-confirm is created by machinery in
        rental_routing (post-#458). In per-repo test DBs without
        rental_routing the push does not exist and only one picking is
        created at confirm; skip rather than fail in that environment.
        """
        modules = self.env["ir.module.module"].search_count(
            [("name", "=", "rental_routing"), ("state", "=", "installed")]
        )
        return bool(modules) and bool(
            self.env["ir.model.fields"]
            .sudo()
            .search_count(
                [("model", "=", "stock.move"), ("name", "=", "rental_out_id")]
            )
        )

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))

        # Product Created A, B, C
        ProductObj = cls.env["product.product"]
        cls.productA = ProductObj.create(
            {"name": "Product A", "type": "consu", "is_storable": True}
        )
        cls.productB = ProductObj.create(
            {"name": "Product B", "type": "consu", "is_storable": True}
        )
        cls.productC = ProductObj.create(
            {"name": "Product C", "type": "consu", "is_storable": True}
        )
        cls.productA.write(
            {
                "pack_ok": True,
                "pack_type": "non_detailed",
                "pack_line_ids": [
                    (0, 0, {"product_id": cls.productB.id, "quantity": 1}),
                    (0, 0, {"product_id": cls.productC.id, "quantity": 2}),
                ],
            }
        )
        # Rental Service (Day) of Product A
        cls.rental_service_day = cls._create_rental_service_day(cls.productA)

        cls.date_start = fields.Date.today()
        cls.date_end = cls.date_start + relativedelta(days=1)

        cls.rental_order = cls.env["sale.order"].create(
            {
                "type_id": cls.rental_sale_type.id,
                "partner_id": cls.partnerA.id,
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": cls.rental_service_day.id,
                            "name": cls.rental_service_day.name,
                            "rental_type": "new_rental",
                            "rental_qty": 1.0,
                            "product_uom": cls.rental_service_day.uom_id.id,
                            "start_date": cls.date_start,
                            "end_date": cls.date_end,
                            "product_uom_qty": 2.0,
                        },
                    )
                ],
            }
        )

    def test_00_rental_product_pack(self):
        if not self._rental_confirm_push_active():
            self.skipTest("rental_routing confirm-push machinery not loaded")
        self.rental_order.action_confirm()
        self.assertEqual(len(self.rental_order.picking_ids), 2)
        for picking in self.rental_order.picking_ids:
            if picking.picking_type_id == self.picking_type_out:
                self.picking_out = picking
                self.assertEqual(len(picking.move_ids), 3)
            if picking.picking_type_id == self.picking_type_in:
                self.picking_in = picking
                self.assertEqual(len(picking.move_ids), 3)
        # The return moves are not chained via move_dest_ids: like in v12,
        # rental_routing's _prepare_rental clears the link and manages the
        # return move via sale.rental instead. Verify the return picking by
        # product/qty correspondence.
        for move in self.picking_out.move_ids:
            if move.product_id == self.productA:
                self.assertEqual(move.product_qty, 1)
            elif move.product_id == self.productB:
                self.assertEqual(move.product_qty, 1)
            elif move.product_id == self.productC:
                self.assertEqual(move.product_qty, 2)
        for move in self.picking_in.move_ids:
            if move.product_id == self.productA:
                self.assertEqual(move.product_qty, 1)
            elif move.product_id == self.productB:
                self.assertEqual(move.product_qty, 1)
            elif move.product_id == self.productC:
                self.assertEqual(move.product_qty, 2)
