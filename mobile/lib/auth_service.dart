import 'package:firebase_auth/firebase_auth.dart';

/// Firebase Authentication (email + password). Roles are NOT decided here: the backend maps a
/// verified Firebase email to a role (FIREBASE_USERS) when the app exchanges the ID token.
class AuthService {
  FirebaseAuth get _fb => FirebaseAuth.instance;

  User? get currentUser => _fb.currentUser;
  Stream<User?> get changes => _fb.userChanges();

  Future<void> signIn(String email, String password) =>
      _fb.signInWithEmailAndPassword(email: email.trim(), password: password);

  /// Creates the account and sends the verification email (the backend refuses unverified ones).
  Future<void> register(String email, String password) async {
    final cred =
        await _fb.createUserWithEmailAndPassword(email: email.trim(), password: password);
    await cred.user?.sendEmailVerification();
  }

  Future<void> sendVerification() async => _fb.currentUser?.sendEmailVerification();

  /// Reloads the user and returns whether the email is verified now.
  Future<bool> checkVerified() async {
    await _fb.currentUser?.reload();
    return _fb.currentUser?.emailVerified ?? false;
  }

  Future<void> resetPassword(String email) => _fb.sendPasswordResetEmail(email: email.trim());

  Future<void> signOut() => _fb.signOut();

  /// A Firebase ID token. [force] asks Google for a fresh one (needed after verifying the email,
  /// because the `email_verified` claim is inside the token).
  Future<String> idToken({bool force = false}) async {
    final user = _fb.currentUser;
    if (user == null) throw StateError('Not signed in to Firebase');
    final token = await user.getIdToken(force);
    if (token == null) throw StateError('Firebase returned no token');
    return token;
  }

  static String describe(Object e) {
    if (e is FirebaseAuthException) {
      switch (e.code) {
        case 'invalid-email':
          return 'That email address is not valid.';
        case 'user-not-found':
        case 'wrong-password':
        case 'invalid-credential':
          return 'Wrong email or password.';
        case 'email-already-in-use':
          return 'There is already an account with this email.';
        case 'weak-password':
          return 'Choose a stronger password (at least 6 characters).';
        case 'user-disabled':
          return 'This account has been disabled.';
        case 'too-many-requests':
          return 'Too many attempts. Try again later.';
        case 'network-request-failed':
          return 'No network connection.';
        case 'operation-not-allowed':
          return 'Email/password sign-in is not enabled in the Firebase project.';
      }
      return e.message ?? 'Sign-in failed (${e.code}).';
    }
    return e.toString();
  }
}
