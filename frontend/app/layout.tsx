import type { Metadata } from 'next';
import { AuthProvider } from '@/lib/auth-context';
import './globals.css';

export const metadata: Metadata = {
  title: 'Vunli',
  description: 'Trợ lý tài chính cá nhân thông minh',
  icons: { icon: '/logo.png', apple: '/logo.png' },
  openGraph: {
    title: 'Vunli AI',
    description: 'Quản lý chi tiêu thông minh hơn',
    images: [{ url: '/ogimage.png', width: 1730, height: 909, alt: 'Vunli AI' }],
  },
  twitter: {
    card: 'summary_large_image',
    title: 'Vunli AI',
    description: 'Quản lý chi tiêu thông minh hơn',
    images: ['/ogimage.png'],
  },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="vi" suppressHydrationWarning>
      <body>
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
