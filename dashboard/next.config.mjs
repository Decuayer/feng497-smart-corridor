/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // The Docker image needs only the traced files; `npm start` needs the normal build.
  output: process.env.BUILD_STANDALONE ? "standalone" : undefined,
};
export default nextConfig;
