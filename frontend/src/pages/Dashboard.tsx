import { useEffect, useState } from "react";
import api from "../services/api";
import type { OrderListResponse } from "../types";

export default function Dashboard() {
  const [orders, setOrders] = useState<OrderListResponse | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .get<OrderListResponse>("/orders", { params: { page: 1, page_size: 10 } })
      .then(({ data }) => setOrders(data))
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  if (loading)
    return <div className="text-center py-12 text-gray-400">Loading...</div>;

  return (
    <div>
      <h1 className="text-2xl font-bold mb-6">My Dashboard</h1>

      {/* Stats */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-8">
        <div className="bg-white rounded-lg border p-6">
          <p className="text-sm text-gray-500">Total Orders</p>
          <p className="text-3xl font-bold">{orders?.total || 0}</p>
        </div>
        <div className="bg-white rounded-lg border p-6">
          <p className="text-sm text-gray-500">Total Spent</p>
          <p className="text-3xl font-bold">
            $
            {orders?.items
              .reduce((sum, o) => sum + o.total_amount, 0)
              .toFixed(2) || "0.00"}
          </p>
        </div>
        <div className="bg-white rounded-lg border p-6">
          <p className="text-sm text-gray-500">Avg Order Value</p>
          <p className="text-3xl font-bold">
            $
            {orders && orders.items.length > 0
              ? (
                  orders.items.reduce((sum, o) => sum + o.total_amount, 0) /
                  orders.items.length
                ).toFixed(2)
              : "0.00"}
          </p>
        </div>
      </div>

      {/* Recent orders */}
      <h2 className="text-lg font-semibold mb-4">Recent Orders</h2>
      {orders && orders.items.length > 0 ? (
        <div className="bg-white rounded-lg border overflow-hidden">
          <table className="w-full text-sm">
            <thead className="bg-gray-50">
              <tr>
                <th className="text-left px-4 py-3">Order ID</th>
                <th className="text-left px-4 py-3">Status</th>
                <th className="text-left px-4 py-3">Items</th>
                <th className="text-right px-4 py-3">Total</th>
                <th className="text-left px-4 py-3">Date</th>
              </tr>
            </thead>
            <tbody>
              {orders.items.map((order) => (
                <tr key={order.order_id} className="border-t">
                  <td className="px-4 py-3 font-mono">#{order.order_id}</td>
                  <td className="px-4 py-3">
                    <span
                      className={`px-2 py-1 rounded-full text-xs ${
                        order.status === "completed"
                          ? "bg-green-100 text-green-700"
                          : "bg-yellow-100 text-yellow-700"
                      }`}
                    >
                      {order.status}
                    </span>
                  </td>
                  <td className="px-4 py-3">{order.items.length}</td>
                  <td className="px-4 py-3 text-right">
                    ${order.total_amount.toFixed(2)}
                  </td>
                  <td className="px-4 py-3 text-gray-500">
                    {new Date(order.created_at).toLocaleDateString()}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="text-gray-500">No orders yet.</p>
      )}
    </div>
  );
}
