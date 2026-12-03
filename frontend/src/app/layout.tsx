import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Content Creation Hub",
  description: "Source-grounded AI video script pipeline",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="antialiased bg-[#D9D9D9] text-[#171717] min-h-screen">
        {children}
      </body>
    </html>
  );
}
