import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:lms_student_app/core/providers/playground_provider.dart';
import 'package:lms_student_app/data/models/playground_program_model.dart';
import 'package:lms_student_app/presentation/screens/playground/playground_screen.dart';

void main() {
  setUp(() {
    SharedPreferences.setMockInitialValues({});
  });

  testWidgets('PlaygroundScreen renders Hero banner, New Program card, and search bar',
      (tester) async {
    tester.view.physicalSize = const Size(1200, 800);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(
      const ProviderScope(
        child: MaterialApp(
          home: PlaygroundScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Coding Playground'), findsOneWidget);
    expect(find.text('New Program'), findsOneWidget);
    expect(find.byType(TextField), findsOneWidget); // Search bar
  });

  testWidgets('Clicking New Program opens editor with default Java template',
      (tester) async {
    tester.view.physicalSize = const Size(1200, 800);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(
      const ProviderScope(
        child: MaterialApp(
          home: PlaygroundScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();

    // Click "+ New Program"
    await tester.tap(find.text('New Program'));
    await tester.pumpAndSettle();

    // Verify Editor is reconstructed
    expect(find.text('Untitled Program'), findsOneWidget);
    expect(find.text('Run Code'), findsOneWidget);
    expect(find.text('Solution.java'), findsOneWidget);
    expect(find.textContaining('Hello from Axisora Playground!'), findsOneWidget);
    expect(find.text('Custom Stdin Input'), findsOneWidget);
  });

  testWidgets('Saved program is displayed as a card and clicking it reconstructs editor',
      (tester) async {
    tester.view.physicalSize = const Size(1200, 800);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    final saved = PlaygroundProgramModel(
      id: 'test_prog_1',
      title: 'Fibonacci Sequence',
      language: 'PYTHON',
      code: 'print("Fibonacci Test Program")',
      customInput: '10',
      createdAt: DateTime.now(),
      updatedAt: DateTime.now(),
    );

    SharedPreferences.setMockInitialValues({
      'axisora_playground_programs_0': jsonEncode([saved.toJson()]),
    });

    await tester.pumpWidget(
      const ProviderScope(
        child: MaterialApp(
          home: PlaygroundScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();

    // Expect the saved card to appear along with New Program card
    expect(find.text('New Program'), findsOneWidget);
    expect(find.text('Fibonacci Sequence'), findsOneWidget);
    expect(find.text('🐍 Python'), findsWidgets);
    expect(find.textContaining('Fibonacci Test Program'), findsOneWidget);

    // Click on saved program card
    await tester.tap(find.text('Fibonacci Sequence'));
    await tester.pumpAndSettle();

    // Editor should be reconstructed with the saved code, language, and custom inputs
    expect(find.text('Fibonacci Sequence'), findsOneWidget);
    expect(find.text('solution.py'), findsOneWidget);
    expect(find.textContaining('Fibonacci Test Program'), findsOneWidget);
    expect(find.text('10'), findsOneWidget); // Custom input reconstructed
  });

  testWidgets(
      'PlaygroundEditorView renders helper toolbar with Tab and comment chips',
      (tester) async {
    tester.view.physicalSize = const Size(1200, 800);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(
      const ProviderScope(
        child: MaterialApp(
          home: PlaygroundScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();

    await tester.tap(find.text('New Program'));
    await tester.pumpAndSettle();

    // Verify Tab helper and syntax chips are visible
    expect(find.text('Tab ⇥'), findsOneWidget);
    expect(find.text('⇤ Shift+Tab'), findsOneWidget);
    expect(find.text('// Comment'), findsOneWidget);
    expect(find.text(':'), findsOneWidget);
    expect(find.text('()'), findsOneWidget);
  });
}

