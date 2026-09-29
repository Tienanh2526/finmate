"use client";

import { useEffect } from 'react';
import { useRouter } from 'next/navigation';
import { useAuth } from '@/lib/auth-context';
import AdminSidebarLayout from '@/components/AdminSidebarLayout';

export default function AdminRouteLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const { role, adminRole, ready, logout } = useAuth();

  useEffect(() => {
    if (ready && role !== 'admin') router.replace('/login');
  }, [ready, role, router]);

  if (!ready || role !== 'admin') return null;

  return (
    <AdminSidebarLayout adminRole={adminRole} logout={() => { logout(); router.push('/login'); }}>
      {children}
    </AdminSidebarLayout>
  );
}
