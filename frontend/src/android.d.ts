/** Only in the Android app, whose web view cannot download by itself. See Main.java. */
interface Window {
  maxLiteAndroid?: { save: (name: string, text: string) => void };
}
