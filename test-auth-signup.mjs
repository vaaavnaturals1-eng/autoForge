import { NeonAuth } from '@neondatabase/auth';

async function testAuth() {
  const auth = new NeonAuth({
    baseUrl: process.env.NEON_AUTH_BASE_URL,
    jwksUrl: process.env.NEON_AUTH_JWKS_URL,
  });

  // Test user
  const testEmail = `test-${Date.now()}@example.com`;
  const testPassword = 'TestPass123!';

  try {
    console.log('Testing Neon Auth email/password sign-up...');
    console.log('Email:', testEmail);
    
    // Sign up
    const signUpResult = await auth.signUp({
      email: testEmail,
      password: testPassword,
    });
    console.log('✅ Sign-up successful:', signUpResult);
    
    // Sign in
    const signInResult = await auth.signIn({
      email: testEmail,
      password: testPassword,
    });
    console.log('✅ Sign-in successful:', signInResult);
    
    // Get current user
    const session = signInResult.session;
    const userResult = await auth.getUser(session);
    console.log('✅ Get user successful:', userResult);
    
    console.log('\n✅ All tests passed! Neon Auth email/password sign-up works.');
    
  } catch (error) {
    console.error('❌ Test failed:', error);
    process.exit(1);
  }
}

testAuth();
