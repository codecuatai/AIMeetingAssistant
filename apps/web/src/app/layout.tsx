/** Khai báo khung HTML, font chữ tiếng Việt và metadata gốc của ứng dụng. */
import type { Metadata } from "next";
import { Be_Vietnam_Pro, JetBrains_Mono, Lora } from "next/font/google";
import { AuthProvider } from "../features/auth/auth-context";
import "../styles/tokens.css";
import "../styles/base.css";

const beVietnam = Be_Vietnam_Pro({
  subsets: ["latin", "vietnamese"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-be-vietnam",
  display: "swap",
});

const lora = Lora({
  subsets: ["latin", "vietnamese"],
  weight: ["500", "600", "700"],
  variable: "--font-lora",
  display: "swap",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin", "vietnamese"],
  weight: ["400", "500", "600"],
  variable: "--font-jetbrains",
  display: "swap",
});

export const metadata: Metadata = {
  title: "Trợ lý họp — Ghi chép & kiểm chứng biên bản bằng âm thanh gốc",
  description:
    "Không gian làm việc giúp chuyển lời nói thành văn bản phân tách người nói, tổng hợp quyết định và đối chiếu từng dòng với đoạn ghi âm gốc.",
};

const themeInitScript = `
(() => {
  try {
    const saved = localStorage.getItem("ai_meeting_theme");
    const theme = saved === "dark" || saved === "light"
      ? saved
      : (window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
    document.documentElement.setAttribute("data-theme", theme);
  } catch {}
})();
`;

/** Đặt phần tử HTML gốc, font và các provider dùng chung cho mọi trang. */
export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html
      lang="vi"
      suppressHydrationWarning
      className={`${beVietnam.variable} ${lora.variable} ${jetbrainsMono.variable}`}
    >
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeInitScript }} />
      </head>
      <body>
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
