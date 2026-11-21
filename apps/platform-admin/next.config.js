function resolveBackendApiUrl() {
  const configured = process.env.BACKEND_API_URL?.trim();
  const requireRemote =
    process.env.UNITECARE_REQUIRE_REMOTE_BACKEND === 'true' ||
    Boolean(process.env.CLOUDFLARE_API_TOKEN);

  if (requireRemote) {
    if (!configured) {
      throw new Error(
        'BACKEND_API_URL must be configured for production Cloudflare Worker builds.'
      );
    }
    let parsed;
    try {
      parsed = new URL(configured);
    } catch {
      throw new Error('BACKEND_API_URL must be a valid HTTPS URL for production builds.');
    }
    const host = parsed.hostname.toLowerCase();
    if (
      parsed.protocol !== 'https:' ||
      host === 'localhost' ||
      host === '127.0.0.1' ||
      host === '::1'
    ) {
      throw new Error('Production BACKEND_API_URL must be a non-localhost HTTPS URL.');
    }
    return configured.replace(/\/+$/, '');
  }

  return (configured || 'http://localhost:8000').replace(/\/+$/, '');
}

/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  transpilePackages: ['@unitecare/api-client'],
  async rewrites() {
    const backendApiUrl = resolveBackendApiUrl();
    return [
      {
        source: '/api/v1/:path*',
        destination: `${backendApiUrl}/api/v1/:path*`,
      },
    ];
  },
};

export default nextConfig;
