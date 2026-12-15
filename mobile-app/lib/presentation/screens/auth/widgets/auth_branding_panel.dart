import 'dart:ui';
import 'package:flutter/material.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/glass_widgets.dart';

/// A rich, premium presentation panel displayed on the left side of Desktop auth screens.
class AuthBrandingPanel extends StatelessWidget {
  final dynamic theme;
  final String orgName;
  final String orgLogoUrl;

  const AuthBrandingPanel({
    super.key,
    required this.theme,
    required this.orgName,
    required this.orgLogoUrl,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 48, vertical: 48),
      decoration: BoxDecoration(
        gradient: LinearGradient(
          colors: [
            const Color(0xFF031128),
            const Color(0xFF071D43),
            theme.primary.withValues(alpha: 0.95),
          ],
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
        ),
      ),
      child: Stack(
        children: [
          Positioned(
            top: -40,
            left: -40,
            child: GlowOrb(color: theme.accent, size: 280),
          ),
          Positioned(
            bottom: -60,
            right: -40,
            child: GlowOrb(color: const Color(0xFF27D9D3), size: 260),
          ),
          Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              // Top: Brand Header
              Row(
                children: [
                  LogoBadge(
                    theme: theme,
                    logoUrl: orgLogoUrl,
                    size: 52,
                  ),
                  const SizedBox(width: 14),
                  Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        orgName,
                        style: const TextStyle(
                          color: Colors.white,
                          fontSize: 22,
                          fontWeight: FontWeight.w800,
                          letterSpacing: 0.5,
                        ),
                      ),
                      Text(
                        'FORGE ACADEMY & LMS',
                        style: TextStyle(
                          color: theme.accent,
                          fontSize: 10.5,
                          fontWeight: FontWeight.w700,
                          letterSpacing: 1.5,
                        ),
                      ),
                    ],
                  ),
                ],
              ),

              // Middle: Compelling Value Proposition & Feature Highlights
              Padding(
                padding: const EdgeInsets.symmetric(vertical: 24.0),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 6),
                      decoration: BoxDecoration(
                        color: const Color(0xFF27D9D3).withValues(alpha: 0.15),
                        borderRadius: BorderRadius.circular(20),
                        border: Border.all(
                          color: const Color(0xFF27D9D3).withValues(alpha: 0.45),
                          width: 1.0,
                        ),
                      ),
                      child: const Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Icon(Icons.bolt_rounded, color: Color(0xFF27D9D3), size: 16),
                          SizedBox(width: 6),
                          Text(
                            'NEXT-GEN LEARNING EXPERIENCE',
                            style: TextStyle(
                              color: Color(0xFF27D9D3),
                              fontSize: 11,
                              fontWeight: FontWeight.w700,
                              letterSpacing: 0.8,
                            ),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(height: 18),
                    const Text(
                      'Master In-Demand Skills.\nCrack Top Placements.\nBuild Your Future.',
                      style: TextStyle(
                        color: Colors.white,
                        fontSize: 34,
                        fontWeight: FontWeight.w900,
                        height: 1.25,
                        letterSpacing: 0.2,
                      ),
                    ),
                    const SizedBox(height: 16),
                    Text(
                      'Access rigorous full-stack courses, interactive coding exercises, real-time mock interviews with live shared IDE, and campus placement tracking.',
                      style: TextStyle(
                        color: Colors.white.withValues(alpha: 0.80),
                        fontSize: 15,
                        height: 1.5,
                      ),
                    ),
                    const SizedBox(height: 28),

                    // Feature highlights
                    _buildFeatureItem(
                      icon: Icons.code_rounded,
                      iconColor: const Color(0xFF27D9D3),
                      title: 'Production-Grade Coding & Projects',
                      desc: 'Java, Python, AI, React & Cloud with automated evaluation.',
                    ),
                    const SizedBox(height: 14),
                    _buildFeatureItem(
                      icon: Icons.videocam_rounded,
                      iconColor: const Color(0xFFA855F7),
                      title: '1-on-1 Mock Interviews & Live IDE',
                      desc: 'Simulate high-stakes technical interviews with mentor feedback.',
                    ),
                    const SizedBox(height: 14),
                    _buildFeatureItem(
                      icon: Icons.work_rounded,
                      iconColor: const Color(0xFF38BDF8),
                      title: 'Campus & Off-Campus Drives',
                      desc: 'Direct hiring partner integrations with round-by-round progress.',
                    ),
                  ],
                ),
              ),

              // Bottom: Stat Pills
              Row(
                children: [
                  _buildStatPill('94%', 'Placement Rate'),
                  const SizedBox(width: 16),
                  _buildStatPill('500+', 'Hiring Partners'),
                  const SizedBox(width: 16),
                  _buildStatPill('10k+', 'Students Trained'),
                ],
              ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildFeatureItem({
    required IconData icon,
    required Color iconColor,
    required String title,
    required String desc,
  }) {
    return ClipRRect(
      borderRadius: BorderRadius.circular(14),
      child: BackdropFilter(
        filter: ImageFilter.blur(sigmaX: 10, sigmaY: 10),
        child: Container(
          padding: const EdgeInsets.all(12),
          decoration: BoxDecoration(
            color: Colors.white.withValues(alpha: 0.05),
            borderRadius: BorderRadius.circular(14),
            border: Border.all(
              color: Colors.white.withValues(alpha: 0.10),
              width: 1.0,
            ),
          ),
          child: Row(
            children: [
              Container(
                width: 38,
                height: 38,
                decoration: BoxDecoration(
                  color: iconColor.withValues(alpha: 0.20),
                  borderRadius: BorderRadius.circular(10),
                  border: Border.all(
                    color: iconColor.withValues(alpha: 0.40),
                    width: 1.0,
                  ),
                ),
                child: Icon(icon, color: iconColor, size: 20),
              ),
              const SizedBox(width: 14),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      title,
                      style: const TextStyle(
                        color: Colors.white,
                        fontSize: 13.5,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      desc,
                      style: TextStyle(
                        color: Colors.white.withValues(alpha: 0.65),
                        fontSize: 11.5,
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildStatPill(String number, String label) {
    return Expanded(
      child: Container(
        padding: const EdgeInsets.symmetric(vertical: 12, horizontal: 10),
        decoration: BoxDecoration(
          color: Colors.black.withValues(alpha: 0.25),
          borderRadius: BorderRadius.circular(12),
          border: Border.all(
            color: Colors.white.withValues(alpha: 0.10),
            width: 1.0,
          ),
        ),
        child: Column(
          children: [
            Text(
              number,
              style: const TextStyle(
                color: Color(0xFF27D9D3),
                fontSize: 18,
                fontWeight: FontWeight.w900,
              ),
            ),
            const SizedBox(height: 2),
            Text(
              label,
              textAlign: TextAlign.center,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: TextStyle(
                color: Colors.white.withValues(alpha: 0.65),
                fontSize: 10.5,
                fontWeight: FontWeight.w600,
              ),
            ),
          ],
        ),
      ),
    );
  }
}
