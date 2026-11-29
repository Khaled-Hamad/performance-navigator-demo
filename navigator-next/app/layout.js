import classic from "./classic.generated.json";

export const metadata = {
  title: "Performance Navigator | Next.js Demo",
  description: "Explore a fictional workspace for people, performance, goals and scheduling.",
};

export default function RootLayout({ children }) {
  const assets = `${process.env.NAVIGATOR_BASE_PATH ?? ""}/navigator-assets`;
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: classic.theme }} />
        <style dangerouslySetInnerHTML={{ __html: classic.tokens }} />
        <link rel="stylesheet" href={`${assets}/${classic.stylesheet}`} />
      </head>
      <body>
        {children}
        <noscript><p className="state">Enable JavaScript to use the fictional Navigator demo.</p></noscript>
      </body>
    </html>
  );
}
