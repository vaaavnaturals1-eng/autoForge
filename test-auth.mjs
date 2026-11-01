import { config } from 'dotenv';
config();

import { createAuthClient } from '@neondatabase/auth';

const baseUrl = process.env.NEON_AUTH_BASE_URL;
console.log('NEON_AUTH_BASE_URL:', baseUrl);

const client = createAuthClient(baseUrl, {
  callbackUrl: 'http://localhost:3000/callback'
});
console.log('Client created');

const testEmail = `test-${Date.now()}@example.com`;
const testPassword = 'TestPass123!';

try {
  console.log('Testing sign-up...');
  const signUp = await client.signUp.email({
    email: testEmail,
    password: testPassword,
    name: 'Test User',
  });
  console.log('✅ Sign-up:', JSON.stringify(signUp, null, 2));

  console.log('Testing sign-in...');
  const signIn = await client.signIn.email({
    email: testEmail,
    password: testPassword,
  });
  console.log('✅ Sign-in:', JSON.stringify(signIn, null, 2));

  console.log('Testing get user...');
  const session = signIn.data?.session;
  console.log('Session:', session);
  if (session) {
    const user = await client.getUser(session.token);
    console.log('✅ Get user:', JSON.stringify(user, null, 2));
  }

  console.log('\n✅ All tests passed!');
} catch (error) {
  console.error('❌ Test failed:', error);
  process.exit(1);
}
