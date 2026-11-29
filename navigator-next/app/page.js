import classic from "./classic.generated.json";
import NavigatorRuntime from "./navigator-runtime";

export default function NavigatorPage() {
  const assets = `${process.env.NAVIGATOR_BASE_PATH ?? ""}/navigator-assets`;
  return (
    <>
      {/* Only the checked-in demo shell is inlined; user records stay in the browser runtime. */}
      <div dangerouslySetInnerHTML={{ __html: classic.markup }} />
      <NavigatorRuntime scripts={classic.scripts.map((path) => `${assets}/${path}`)} />
    </>
  );
}
