"use client";

import { useEffect } from 'react';
import { useRouter } from 'next/navigation';
import { useAuth } from '@/lib/auth-context';
import { LandingPage } from '@/components/landing/LandingPage';

export default function Home() {
  const router = useRouter();
  const { role, ready } = useAuth();

  useEffect(() => {
    if (!ready) return;
    if (role === 'admin') router.replace('/admin/dashboard');
    else if (role === 'user') router.replace('/user/dashboard');
  }, [ready, role, router]);

  if (!ready || role === 'admin' || role === 'user') return null;

  return <LandingPage />;
}
