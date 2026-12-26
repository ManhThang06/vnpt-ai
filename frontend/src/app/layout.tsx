import type { Metadata } from "next";
import { Be_Vietnam_Pro, JetBrains_Mono } from "next/font/google";
import { Toaster } from "sonner";
import "./globals.css";

const beVietnamPro = Be_Vietnam_Pro({
  variable: "--font-be-vietnam-pro",
  subsets: ["latin", "vietnamese"],
  weight: ["400", "500", "600", "700"],
  display: "swap",
});

const jetBrainsMono = JetBrains_Mono({
  variable: "--font-jetbrains-mono",
  subsets: ["latin", "vietnamese"],
  weight: ["400", "500", "600", "700"],
  display: "swap",
});

export const metadata: Metadata = {
  title: "SafePay Enterprise — Quản trị Chi tiêu & Phòng thủ Giao dịch | VNPT AI Hackathon",
  description:
    "Kế thừa SafePay v0.2.1 — Nền tảng Trợ lý Tài chính, Đối soát 3-Way Match, Phê duyệt theo Lô & Bảo mật Zero-PII theo hệ sinh thái VNPT.",
};

// Inherited helper stripping browser extension hydration attributes
const STRIP_EXTENSION_ATTRS_SCRIPT = `(function(){try{var c=function(r){if(!r||!r.querySelectorAll)return;var l=r.querySelectorAll("[bis_skin_checked]");for(var i=0;i<l.length;i++)l[i].removeAttribute("bis_skin_checked")};c(document.documentElement);var o=new MutationObserver(function(m){for(var i=0;i<m.length;i++){var x=m[i];if(x.type==="attributes"&&x.attributeName==="bis_skin_checked"&&x.target){x.target.removeAttribute("bis_skin_checked")}else if(x.type==="childList"){for(var j=0;j<x.addedNodes.length;j++){var n=x.addedNodes[j];if(n&&n.nodeType===1){if(n.hasAttribute&&n.hasAttribute("bis_skin_checked"))n.removeAttribute("bis_skin_checked");c(n)}}}}});o.observe(document.documentElement,{attributes:true,attributeFilter:["bis_skin_checked"],childList:true,subtree:true});window.addEventListener("load",function(){setTimeout(function(){o.disconnect()},2000)},{once:true});setTimeout(function(){o.disconnect()},6000)}catch(e){}})();`;

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="vi"
      suppressHydrationWarning
      className={`${beVietnamPro.variable} ${jetBrainsMono.variable} antialiased`}
    >
      <head suppressHydrationWarning>
        <script
          id="strip-ext-attrs"
          suppressHydrationWarning
          dangerouslySetInnerHTML={{ __html: STRIP_EXTENSION_ATTRS_SCRIPT }}
        />
      </head>
      <body suppressHydrationWarning className="font-sans min-h-screen">
        {children}
        <Toaster position="bottom-right" richColors closeButton duration={3000} />
      </body>
    </html>
  );
}
