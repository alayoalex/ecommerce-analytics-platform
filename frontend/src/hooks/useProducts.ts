import { useCallback, useEffect, useState } from "react";
import api from "../services/api";
import type { Product, ProductDetail, ProductListResponse, Department } from "../types";

export function useProducts(params?: {
  page?: number;
  pageSize?: number;
  departmentId?: number;
  search?: string;
}) {
  const [products, setProducts] = useState<Product[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);

  const fetchProducts = useCallback(async () => {
    setLoading(true);
    try {
      const { data } = await api.get<ProductListResponse>("/products", {
        params: {
          page: params?.page || 1,
          page_size: params?.pageSize || 20,
          department_id: params?.departmentId,
          search: params?.search,
        },
      });
      setProducts(data.items);
      setTotal(data.total);
    } catch {
      // handled by interceptor
    } finally {
      setLoading(false);
    }
  }, [params?.page, params?.pageSize, params?.departmentId, params?.search]);

  useEffect(() => {
    fetchProducts();
  }, [fetchProducts]);

  return { products, total, loading, refetch: fetchProducts };
}

export function useProductDetail(productId: number | null) {
  const [product, setProduct] = useState<ProductDetail | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!productId) return;
    setLoading(true);
    api
      .get<ProductDetail>(`/products/${productId}`)
      .then(({ data }) => setProduct(data))
      .catch(() => setProduct(null))
      .finally(() => setLoading(false));
  }, [productId]);

  return { product, loading };
}

export function useDepartments() {
  const [departments, setDepartments] = useState<Department[]>([]);

  useEffect(() => {
    api
      .get<Department[]>("/products/departments")
      .then(({ data }) => setDepartments(data))
      .catch(() => {});
  }, []);

  return departments;
}
