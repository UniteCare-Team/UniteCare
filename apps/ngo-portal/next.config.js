/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  transpilePackages: ['@unitecare/api-client'],
  async rewrites() {
    return [
      {
        source: '/api/v1/onboarding/auth/register',
        destination: `${process.env.BACKEND_API_URL || 'http://localhost:8000'}/api/v1/onboarding/register`,
      },
      {
        source: '/api/v1/onboarding/auth/verify-email',
        destination: `${process.env.BACKEND_API_URL || 'http://localhost:8000'}/api/v1/onboarding/verify-email`,
      },
      {
        source: '/api/v1/:path*',
        destination: `${process.env.BACKEND_API_URL || 'http://localhost:8000'}/api/v1/:path*`,
      },
    ];
  },
};

module.exports = nextConfig;
