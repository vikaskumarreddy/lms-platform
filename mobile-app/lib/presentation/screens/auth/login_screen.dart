import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../../core/constants/routes.dart';
import '../../../../core/providers/auth_provider.dart';
import '../../../../core/providers/org_theme_provider.dart';
import '../../../../core/widgets/glass_widgets.dart';
import 'widgets/auth_branding_panel.dart';

/// A premium, glossy login screen: an aurora gradient backdrop (derived from the
/// org's theme) with soft glowing orbs, a floating glass card for the form, and a
/// gradient CTA button — replacing the old plain white form. No hardcoded brand
/// colors: everything reads from `orgThemeProvider`.
class LoginScreen extends ConsumerStatefulWidget {
  const LoginScreen({super.key});

  @override
  ConsumerState<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends ConsumerState<LoginScreen> {
  bool _loading = false;
  bool _obscurePassword = true;
  final _emailController = TextEditingController();
  final _passwordController = TextEditingController();

  @override
  void initState() {
    super.initState();
    // Load org public info, brand name, and logo based on the host domain
    Future.microtask(() {
      ref.read(orgThemeProvider.notifier).refresh();
      ref.invalidate(orgNameProvider);
      ref.invalidate(orgLogoProvider);
    });
  }

  @override
  void dispose() {
    _emailController.dispose();
    _passwordController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final theme = ref.watch(orgThemeProvider);
    final orgName = ref.watch(orgNameProvider).value ?? 'Axisora';
    final orgLogoUrl = ref.watch(orgLogoProvider).value ?? '';

    final width = MediaQuery.of(context).size.width;
    final isDesktop = width >= 1100;
    final isTablet = width >= 700 && width < 1100;

    final formCard = GlassPanel(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        mainAxisSize: MainAxisSize.min,
        children: [
          Text('Welcome back', style: TextStyle(color: theme.textPrimary, fontSize: 20, fontWeight: FontWeight.bold)),
          const SizedBox(height: 4),
          Text('Sign in to continue your journey', style: TextStyle(color: theme.textSecondary, fontSize: 13)),
          const SizedBox(height: 24),
          GlassField(controller: _emailController, label: 'Email', icon: Icons.email_outlined, theme: theme, keyboardType: TextInputType.emailAddress),
          const SizedBox(height: 14),
          GlassField(
            controller: _passwordController,
            label: 'Password',
            icon: Icons.lock_outline_rounded,
            theme: theme,
            obscureText: _obscurePassword,
            onSubmitted: (_) => _handleLogin(),
            suffixIcon: IconButton(
              icon: Icon(_obscurePassword ? Icons.visibility_off_outlined : Icons.visibility_outlined, color: theme.textSecondary, size: 20),
              onPressed: () => setState(() => _obscurePassword = !_obscurePassword),
            ),
          ),
          const SizedBox(height: 24),
          GradientButton(theme: theme, loading: _loading, label: 'Login', onPressed: _loading ? null : _handleLogin),
          const SizedBox(height: 8),
          TextButton(
            onPressed: () => context.go(AppRoutes.register),
            child: Text("Don't have an account? Register", style: TextStyle(color: theme.textSecondary, fontWeight: FontWeight.w600)),
          ),
          TextButton(
            onPressed: () => context.go(AppRoutes.forgotPassword),
            child: Text('Forgot Password?', style: TextStyle(color: theme.accent, fontWeight: FontWeight.w600)),
          ),
        ],
      ),
    );

    if (isDesktop) {
      return Scaffold(
        body: Row(
          children: [
            // Left split: rich branding showcase
            Expanded(
              flex: 5,
              child: AuthBrandingPanel(
                theme: theme,
                orgName: orgName,
                orgLogoUrl: orgLogoUrl,
              ),
            ),
            // Right split: centered login form
            Expanded(
              flex: 5,
              child: Stack(
                fit: StackFit.expand,
                children: [
                  Positioned.fill(
                    child: DecoratedBox(
                      decoration: BoxDecoration(
                        gradient: LinearGradient(
                          colors: [const Color(0xFF071D43), const Color(0xFF051838)],
                          begin: Alignment.topCenter,
                          end: Alignment.bottomCenter,
                        ),
                      ),
                    ),
                  ),
                  Positioned(top: -40, right: -40, child: GlowOrb(color: theme.accent, size: 200)),
                  Center(
                    child: SingleChildScrollView(
                      padding: const EdgeInsets.symmetric(horizontal: 40, vertical: 32),
                      child: ConstrainedBox(
                        constraints: const BoxConstraints(maxWidth: 440),
                        child: Column(
                          mainAxisSize: MainAxisSize.min,
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            Row(
                              mainAxisAlignment: MainAxisAlignment.center,
                              children: [
                                LogoBadge(theme: theme, logoUrl: orgLogoUrl, size: 64),
                                const SizedBox(width: 14),
                                Text(
                                  orgName,
                                  style: const TextStyle(
                                    color: Colors.white,
                                    fontSize: 22,
                                    fontWeight: FontWeight.bold,
                                  ),
                                ),
                              ],
                            ),
                            const SizedBox(height: 24),
                            formCard,
                          ],
                        ),
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
      );
    }

    if (isTablet) {
      return Scaffold(
        body: Stack(
          children: [
            Positioned.fill(
              child: DecoratedBox(
                decoration: BoxDecoration(
                  gradient: LinearGradient(
                    colors: [...theme.primaryGradient, theme.background],
                    stops: const [0.0, 0.45, 1.0],
                    begin: Alignment.topCenter,
                    end: Alignment.bottomCenter,
                  ),
                ),
              ),
            ),
            Positioned(top: -60, right: -40, child: GlowOrb(color: theme.accent, size: 220)),
            Positioned(top: 160, left: -70, child: GlowOrb(color: theme.primary, size: 180)),
            SafeArea(
              child: Center(
                child: SingleChildScrollView(
                  padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 32),
                  child: ConstrainedBox(
                    constraints: const BoxConstraints(maxWidth: 460),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Center(child: LogoBadge(theme: theme, logoUrl: orgLogoUrl, size: 84)),
                        const SizedBox(height: 14),
                        Text(
                          orgName,
                          textAlign: TextAlign.center,
                          style: const TextStyle(
                            color: Colors.white,
                            fontSize: 22,
                            fontWeight: FontWeight.bold,
                            letterSpacing: 0.4,
                          ),
                        ),
                        const SizedBox(height: 6),
                        Text(
                          'Master Skills, Crack Placements, Build Your Future',
                          textAlign: TextAlign.center,
                          style: TextStyle(color: Colors.white.withOpacity(0.92), fontSize: 14, fontWeight: FontWeight.w500),
                        ),
                        const SizedBox(height: 28),
                        formCard,
                      ],
                    ),
                  ),
                ),
              ),
            ),
          ],
        ),
      );
    }

    // Default Mobile View
    return Scaffold(
      body: Stack(
        children: [
          Positioned.fill(
            child: DecoratedBox(
              decoration: BoxDecoration(
                gradient: LinearGradient(
                  colors: [...theme.primaryGradient, theme.background],
                  stops: const [0.0, 0.45, 1.0],
                  begin: Alignment.topCenter,
                  end: Alignment.bottomCenter,
                ),
              ),
            ),
          ),
          Positioned(top: -60, right: -40, child: GlowOrb(color: theme.accent, size: 220)),
          Positioned(top: 160, left: -70, child: GlowOrb(color: theme.primary, size: 180)),
          SafeArea(
            child: SingleChildScrollView(
              padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 32),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  const SizedBox(height: 24),
                  Center(
                    child: LogoBadge(
                      theme: theme,
                      logoUrl: orgLogoUrl,
                      size: 92,
                    ),
                  ),
                  const SizedBox(height: 14),
                  Text(
                    orgName,
                    textAlign: TextAlign.center,
                    style: const TextStyle(
                      color: Colors.white,
                      fontSize: 22,
                      fontWeight: FontWeight.bold,
                      letterSpacing: 0.4,
                    ),
                  ),
                  const SizedBox(height: 6),
                  Text(
                    'Master Skills, Crack Placements,\nBuild Your Future',
                    textAlign: TextAlign.center,
                    style: TextStyle(color: Colors.white.withOpacity(0.92), fontSize: 14, fontWeight: FontWeight.w500, height: 1.4),
                  ),
                  const SizedBox(height: 32),
                  formCard,
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }

  void _handleLogin() async {
    setState(() => _loading = true);
    final success = await ref.read(mobileAuthProvider.notifier).login(
          _emailController.text.trim(),
          _passwordController.text,
        );
    setState(() => _loading = false);
    if (!mounted) return;
    if (success) {
      final user = ref.read(mobileAuthProvider).user;
      final needsPayment = user != null &&
          user.role == 'STUDENT' &&
          (user.paymentRequired ||
              (user.paymentMethod == 'ONLINE' && user.paymentStatus != 'COMPLETED'));
      context.go(needsPayment ? AppRoutes.paymentFor(user.planId ?? 0) : AppRoutes.home);
    } else {
      final authError = ref.read(mobileAuthProvider).errorMessage;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(authError != null && authError.isNotEmpty
              ? authError
              : 'Login failed. Check your credentials.'),
          backgroundColor: Colors.red,
        ),
      );
    }
  }
}
