"use client";

import { useEffect } from 'react';
import { useRouter } from 'next/navigation';
import { useAuth } from '@/lib/auth-context';
import UserSidebarLayout from '@/components/UserSidebarLayout';

export default function UserRouteLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const { role, ready, logout } = useAuth();

  useEffect(() => {
    if (ready && role !== 'user') router.replace('/login');
  }, [ready, role, router]);

  if (!ready || role !== 'user') return null;

  return (
    <UserSidebarLayout logout={() => { logout(); router.push('/login'); }}>
      {children}
    </UserSidebarLayout>
  );
}
