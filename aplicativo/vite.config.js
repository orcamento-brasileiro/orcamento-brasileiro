import { defineConfig } from "vite";

export default defineConfig({ base: "./", build: { target: "es2022" }, server: { watch: { ignored: ["**/android/**", "**/ios/**", "**/_*"] } } });
