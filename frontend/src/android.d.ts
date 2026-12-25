/** Only in the Android app, which has things the web view cannot do by itself. See Main.java. */
interface Window {
  maxLiteAndroid?: { save: (name: string, text: string) => void; addFiles: () => void };
}
