import 'dart:convert';

/// Represents a student's saved code playground project / program.
class PlaygroundProgramModel {
  final String id;
  final String title;
  final String language; // 'JAVA' or 'PYTHON'
  final String code;
  final String customInput;
  final String? lastOutput;
  final String? lastVerdict;
  final DateTime createdAt;
  final DateTime updatedAt;

  PlaygroundProgramModel({
    required this.id,
    required this.title,
    required this.language,
    required this.code,
    this.customInput = '',
    this.lastOutput,
    this.lastVerdict,
    required this.createdAt,
    required this.updatedAt,
  });

  PlaygroundProgramModel copyWith({
    String? id,
    String? title,
    String? language,
    String? code,
    String? customInput,
    String? lastOutput,
    String? lastVerdict,
    DateTime? createdAt,
    DateTime? updatedAt,
  }) {
    return PlaygroundProgramModel(
      id: id ?? this.id,
      title: title ?? this.title,
      language: language ?? this.language,
      code: code ?? this.code,
      customInput: customInput ?? this.customInput,
      lastOutput: lastOutput ?? this.lastOutput,
      lastVerdict: lastVerdict ?? this.lastVerdict,
      createdAt: createdAt ?? this.createdAt,
      updatedAt: updatedAt ?? this.updatedAt,
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'id': id,
      'title': title,
      'language': language,
      'code': code,
      'customInput': customInput,
      'lastOutput': lastOutput,
      'lastVerdict': lastVerdict,
      'createdAt': createdAt.toIso8601String(),
      'updatedAt': updatedAt.toIso8601String(),
    };
  }

  factory PlaygroundProgramModel.fromJson(Map<String, dynamic> json) {
    return PlaygroundProgramModel(
      id: json['id'] as String? ?? 'prog_${DateTime.now().millisecondsSinceEpoch}',
      title: json['title'] as String? ?? 'Untitled Program',
      language: (json['language'] as String? ?? 'JAVA').toUpperCase(),
      code: json['code'] as String? ?? '',
      customInput: json['customInput'] as String? ?? '',
      lastOutput: json['lastOutput'] as String?,
      lastVerdict: json['lastVerdict'] as String?,
      createdAt: json['createdAt'] != null
          ? DateTime.tryParse(json['createdAt'] as String) ?? DateTime.now()
          : DateTime.now(),
      updatedAt: json['updatedAt'] != null
          ? DateTime.tryParse(json['updatedAt'] as String) ?? DateTime.now()
          : DateTime.now(),
    );
  }

  static String defaultJavaTemplate = '''import java.util.*;

public class Solution {
    public static void main(String[] args) {
        Scanner scanner = new Scanner(System.in);
        // Write your solution here
        System.out.println("Hello from Axisora Playground!");
    }
}
''';

  static String defaultPythonTemplate = '''import sys

def main():
    # Write your solution here
    print("Hello from Axisora Playground!")

if __name__ == '__main__':
    main()
''';
}
